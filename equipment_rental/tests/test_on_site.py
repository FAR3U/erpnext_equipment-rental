"""Tests on a real ERPNext with a French company. They are skipped with a simulated Frappe."""

import io
import unittest
from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, get_last_day, nowdate

ON_SITE = isinstance(getattr(frappe, "__version__", None), str)
ITEM = "Test Micro"
ASSET_ITEM = "Test Micro (immobilisation)"


def insert(doctype, **values):
	return frappe.get_doc({"doctype": doctype, **values}).insert(ignore_permissions=True)


def account(number):
	return frappe.db.get_value("Account", {"account_number": number}, "name")


def at(days, hour=8):
	return f"{add_days(nowdate(), days)} {hour:02d}:00:00"


@unittest.skipUnless(ON_SITE, "needs a real site")
class TestOnSite(unittest.TestCase):
	def setUp(self):
		frappe.set_user("Administrator")
		self.addCleanup(frappe.db.rollback)
		self.company = frappe.db.get_value("Company", {"country": "France"}, "name")
		insert("Item Group", item_group_name="Test Son", parent_item_group="All Item Groups")
		for code, group, price in ((ITEM, "Test Son", 100), ("Test Technicien", "Services", 400)):
			insert("Item", item_code=code, item_group=group, stock_uom="Unit", is_stock_item=0)
			insert("Item Price", item_code=code, price_list="Standard Renting", price_list_rate=price)
		self.customer = insert(
			"Customer",
			customer_name="Test Client",
			customer_type="Company",
			customer_group="Commercial",
			territory="All Territories",
			siret="98765432100017",
		).name
		self.units = [insert("Rental Unit", unit_code=f"TEST-{n}", item=ITEM).name for n in (1, 2, 3)]

	def make_document(self, doctype="Quotation", quantity=2, days=3, submit=False, **values):
		party = {"quotation_to": "Customer", "party_name": self.customer}
		if doctype != "Quotation":
			party = {"customer": self.customer, "delivery_date": add_days(nowdate(), 30)}
		doc = insert(
			doctype,
			company=self.company,
			selling_price_list="Standard Renting",
			items=[
				{"item_code": ITEM, "qty": quantity, "rental_days": days, "rental_base_rate": 100},
				{"item_code": "Test Technicien", "qty": 1, "rental_days": days, "rental_base_rate": 400},
			],
			**party,
			**values,
		)
		if submit:
			doc.submit()
		return doc

	def book(self, doc, start=None, end=None):
		from equipment_rental.booking import book

		return book(doc.doctype, doc.name, start or at(10), end or at(12, 20))

	def get_bookings(self, **filters):
		return frappe.get_all(
			"Rental Booking", filters=filters, fields=["unit", "status", "source_name"], order_by="unit"
		)

	# Installation

	def test_installation(self):
		settings = frappe.get_doc("Rental Settings")
		self.assertEqual([row.days for row in settings.coefficients], [1, 5, 16, 19, 30, 360])
		self.assertEqual(frappe.db.get_value("Price List", "Standard Renting", "currency"), "EUR")
		self.assertEqual(
			frappe.db.get_single_value("Selling Settings", "selling_price_list"), "Standard Renting"
		)
		for doctype in ("Quotation", "Sales Invoice"):
			self.assertTrue(frappe.get_meta(doctype).has_field("rental_discount"))

	# Prices and documents

	def test_prices_and_print_formats(self):
		quotation = self.make_document()
		self.assertEqual([row.rate for row in quotation.items], [200, 1200])
		self.assertEqual(quotation.net_total, 1600)
		html = frappe.get_print("Quotation", quotation.name, print_format="Devis Location")
		self.assertIn("98765432100017", html)

		invoice = self.make_document("Sales Invoice", due_date=add_days(nowdate(), 15), submit=True)
		self.assertEqual(invoice.net_total, 1600)
		for name in ("Facture Location", "Facture Location Compacte"):
			self.assertIn(
				"98765432100017", frappe.get_print("Sales Invoice", invoice.name, print_format=name)
			)

	# Calendar

	def test_book_and_move(self):
		quotation = self.make_document()
		self.assertEqual(
			self.book(quotation), {"booked": ["TEST-1", "TEST-2"], "missing": [], "untracked": []}
		)
		# Again: nothing is booked twice
		self.book(quotation)
		self.assertEqual([row.unit for row in self.get_bookings()], ["TEST-1", "TEST-2"])

		# Another customer on the same dates: one is left
		other = self.make_document()
		result = self.book(other)
		self.assertEqual((result["booked"], result["missing"]), (["TEST-3"], [{"item": ITEM, "quantity": 1}]))
		# Moved to free dates, it gets both, and keeps its first object
		result = self.book(other, at(13), at(14))
		self.assertEqual((set(result["booked"]), result["missing"]), ({"TEST-3", "TEST-1"}, []))
		self.assertEqual(len(self.get_bookings()), 4)

	def test_smaller_quantity_frees_objects(self):
		quotation = self.make_document(quantity=3)
		self.book(quotation)
		quotation.items[0].qty = 1
		quotation.save()
		self.assertEqual(self.book(quotation)["booked"], ["TEST-1"])
		self.assertEqual(len(self.get_bookings()), 1)

	def test_an_object_is_never_booked_twice(self):
		values = {"unit": "TEST-1", "customer": self.customer}
		insert("Rental Booking", starts_on=at(1), ends_on=at(3), **values)
		# The same day, after its return
		insert("Rental Booking", starts_on=at(3), ends_on=at(4), **values)
		for start, end in ((at(2), at(5)), (at(0), at(6)), (at(1, 9), at(1, 10))):
			self.assertRaises(
				frappe.ValidationError, insert, "Rental Booking", starts_on=start, ends_on=end, **values
			)
		self.assertRaises(
			frappe.ValidationError, insert, "Rental Booking", starts_on=at(9), ends_on=at(8), **values
		)

	def test_out_and_back(self):
		booking = insert("Rental Booking", unit="TEST-1", starts_on=at(-2), ends_on=at(5))
		booking.status = "Sorti"
		booking.save()
		booking.status = "Rentré"
		booking.save()
		# Back early: free for the end of the period
		insert("Rental Booking", unit="TEST-1", starts_on=at(1), ends_on=at(4))

	def test_an_invoice_takes_over_the_booking_of_its_quotation(self):
		from erpnext.selling.doctype.quotation.quotation import make_sales_invoice

		quotation = self.make_document(submit=True)
		self.book(quotation)
		invoice = make_sales_invoice(quotation.name)
		invoice.insert()
		self.assertEqual(self.book(invoice)["booked"], ["TEST-1", "TEST-2"])
		self.assertEqual({row.source_name for row in self.get_bookings()}, {invoice.name})

	def test_an_order_takes_over_the_booking_of_its_quotation(self):
		from erpnext.selling.doctype.quotation.quotation import make_sales_order

		quotation = self.make_document(submit=True)
		self.book(quotation)
		order = make_sales_order(quotation.name)
		order.delivery_date = add_days(nowdate(), 30)
		order.insert()
		self.assertEqual([row.rate for row in order.items], [200, 1200])
		# Other dates: the bookings move
		self.book(order, at(20), at(22))
		self.assertEqual({row.source_name for row in self.get_bookings()}, {order.name})
		self.assertEqual(len(self.get_bookings()), 2)

	def test_cancelled_and_deleted_documents_free_the_objects(self):
		quotation = self.make_document(submit=True)
		self.book(quotation)
		quotation.cancel()
		self.assertEqual({row.status for row in self.get_bookings()}, {"Annulé"})
		draft = self.make_document()
		self.assertEqual(self.book(draft)["booked"], ["TEST-1", "TEST-2"])
		draft.delete()
		self.assertEqual(self.get_bookings(source_name=draft.name), [])

	def test_calendar_of_one_object(self):
		from frappe.desk.calendar import get_events

		self.book(self.make_document())
		events = get_events(
			"Rental Booking",
			nowdate(),
			add_days(nowdate(), 30),
			field_map='{"start": "starts_on", "end": "ends_on", "id": "name", "title": "title"}',
			filters='[["Rental Booking", "unit", "=", "TEST-1"]]',
		)
		self.assertEqual([event.title for event in events], ["TEST-1 - Test Client"])
		self.assertTrue(events[0].color)

	# Fixed assets

	def make_asset(self):
		cost_center = frappe.db.get_value("Company", self.company, "cost_center")
		frappe.db.set_value(
			"Company",
			self.company,
			{"disposal_account": account("757"), "depreciation_cost_center": cost_center},
		)
		frappe.clear_document_cache("Company", self.company)
		insert(
			"Asset Category",
			asset_category_name="Test Matériel",
			accounts=[
				{
					"company_name": self.company,
					"fixed_asset_account": account("2154"),
					"accumulated_depreciation_account": account("2815"),
					"depreciation_expense_account": account("68112"),
				}
			],
		)
		insert("Location", location_name="Test Dépôt")
		insert(
			"Item",
			item_code=ASSET_ITEM,
			item_group="Test Son",
			stock_uom="Unit",
			is_stock_item=0,
			is_fixed_asset=1,
			asset_category="Test Matériel",
		)
		asset = insert(
			"Asset",
			asset_name="Test Micro 1",
			item_code=ASSET_ITEM,
			company=self.company,
			location="Test Dépôt",
			is_existing_asset=1,
			purchase_date=add_days(nowdate(), -600),
			available_for_use_date=add_days(nowdate(), -600),
			gross_purchase_amount=3600,
			asset_quantity=1,
			calculate_depreciation=1,
			opening_accumulated_depreciation=1800,
			opening_number_of_booked_depreciations=18,
			finance_books=[
				{
					"depreciation_method": "Straight Line",
					"total_number_of_depreciations": 36,
					"frequency_of_depreciation": 1,
					"depreciation_start_date": get_last_day(add_days(nowdate(), -45)),
				}
			],
		)
		asset.submit()
		return asset

	def import_file(self, doctype, rows, submit=False):
		"""Import an Excel file whose columns are field names, as the Data Import page does."""
		from frappe.core.doctype.data_import.importer import Importer
		from openpyxl import Workbook

		self.assertTrue(frappe.get_meta(doctype).allow_import, doctype)
		workbook = Workbook()
		workbook.active.append(list(rows[0]))
		for row in rows:
			workbook.active.append(list(row.values()))
		content = io.BytesIO()
		workbook.save(content)
		file = insert("File", file_name=f"{doctype}.xlsx", content=content.getvalue(), is_private=1)
		data_import = insert(
			"Data Import",
			import_file=file.file_url,
			reference_doctype=doctype,
			import_type="Insert New Records",
			submit_after_import=int(submit),
		)
		with patch.object(frappe.db, "commit"):
			log = Importer(doctype, data_import=data_import).import_data()
		self.assertTrue(log, data_import.template_warnings)
		failures = frappe.get_all(
			"Data Import Log",
			filters={"data_import": data_import.name, "success": 0},
			fields=["messages", "exception"],
		)
		self.assertEqual((len(log), failures), (len(rows), []))

	def test_import_of_assets_and_objects(self):
		self.import_file(
			"Asset Category",
			[
				{
					"asset_category_name": "Test Import",
					"accounts.company_name": self.company,
					"accounts.fixed_asset_account": account("2154"),
					"accounts.accumulated_depreciation_account": account("2815"),
					"accounts.depreciation_expense_account": account("68112"),
				}
			],
		)
		self.import_file("Location", [{"location_name": "Test Lieu"}])
		self.import_file(
			"Item",
			[
				{
					"item_code": ASSET_ITEM,
					"item_name": ASSET_ITEM,
					"item_group": "Test Son",
					"stock_uom": "Unit",
					"is_stock_item": 0,
					"is_fixed_asset": 1,
					"asset_category": "Test Import",
				}
			],
		)
		purchase = add_days(nowdate(), -600)
		self.import_file(
			"Asset",
			[
				{
					"asset_name": code,
					"item_code": ASSET_ITEM,
					"asset_category": "Test Import",
					"company": self.company,
					"location": "Test Lieu",
					"is_existing_asset": 1,
					"purchase_date": purchase,
					"available_for_use_date": purchase,
					"gross_purchase_amount": 3600,
					"asset_quantity": 1,
					"calculate_depreciation": 1,
					"opening_accumulated_depreciation": 1800,
					"opening_number_of_booked_depreciations": 18,
					"finance_books.depreciation_method": "Straight Line",
					"finance_books.total_number_of_depreciations": 36,
					"finance_books.frequency_of_depreciation": 1,
					"finance_books.depreciation_start_date": str(get_last_day(add_days(nowdate(), -45))),
				}
				for code in ("TEST-11", "TEST-12")
			],
			submit=True,
		)
		self.import_file(
			"Rental Unit",
			[
				{"unit_code": code, "item": ITEM, "status": "En service", "serial_no": None}
				for code in ("TEST-11", "TEST-12", "TEST-13")
			],
		)
		for code in ("TEST-11", "TEST-12"):
			asset = frappe.db.get_value("Rental Unit", code, "asset")
			self.assertEqual(frappe.db.get_value("Asset", asset, ["asset_name", "docstatus"]), (code, 1))
		self.assertFalse(frappe.db.get_value("Rental Unit", "TEST-13", "asset"))

	def test_the_item_of_an_asset_cannot_be_rented(self):
		self.make_asset()
		self.assertRaises(frappe.ValidationError, insert, "Rental Unit", unit_code="TEST-4", item=ASSET_ITEM)

	def test_rent_depreciate_then_sell(self):
		from erpnext.assets.doctype.asset.asset import make_sales_invoice
		from erpnext.assets.doctype.asset.depreciation import post_depreciation_entries

		from equipment_rental.booking import get_unit_summary

		asset = self.make_asset()
		unit = frappe.get_doc("Rental Unit", "TEST-1")
		unit.asset = asset.name
		unit.save()

		# Rented and invoiced: the asset stays
		rental = self.make_document("Sales Invoice", due_date=add_days(nowdate(), 15), submit=True)
		self.book(rental)
		asset.reload()
		self.assertNotEqual(asset.status, "Sold")

		# Depreciated by the scheduler of ERPNext
		frappe.db.set_single_value("Accounts Settings", "book_asset_depreciation_entry_automatically", 1)
		with patch.object(frappe.db, "commit"):
			post_depreciation_entries()
		value = get_unit_summary("TEST-1")["asset"]["value"]
		self.assertLess(value, 1800)
		self.assertGreater(value, 1500)

		sale = make_sales_invoice(asset.name, ASSET_ITEM, self.company)
		sale.customer = self.customer
		sale.due_date = add_days(nowdate(), 15)
		sale.items[0].rate = 2000
		sale.insert()
		# Still booked for the rental
		self.assertRaises(frappe.ValidationError, sale.submit)
		frappe.get_doc("Sales Invoice", rental.name).cancel()

		sale.reload()
		sale.submit()
		asset.reload()
		unit.reload()
		self.assertEqual((asset.status, unit.status, unit.sales_invoice), ("Sold", "Vendu", sale.name))
		self.assertRaises(
			frappe.ValidationError, insert, "Rental Booking", unit="TEST-1", starts_on=at(40), ends_on=at(41)
		)
		entries = frappe.get_all(
			"GL Entry",
			filters={"voucher_no": sale.name, "is_cancelled": 0},
			fields=["account", "debit", "credit"],
		)
		balance = {row.account: flt(row.debit - row.credit, 2) for row in entries}
		self.assertAlmostEqual(sum(balance.values()), 0, 2)
		self.assertEqual(balance[account("2154")], -3600)

		sale.cancel()
		unit.reload()
		self.assertEqual((unit.status, unit.sales_invoice), ("En service", None))
