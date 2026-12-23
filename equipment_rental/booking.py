"""Bookings of the objects for rent, and their link with the fixed assets of ERPNext.

A Rental Unit is one physical object. A Rental Booking keeps it for one period: it is what the calendar
shows. The documents (quotation, order, invoice) book as many objects as they have on their lines.

A unit may point to an Asset. ERPNext depreciates and sells the asset; the unit only follows its status.
"""

from collections import defaultdict
from math import ceil

import frappe
from frappe.utils import escape_html, flt, get_datetime, now_datetime

from equipment_rental.settings import get_rental_groups

IN_SERVICE = "En service"
SOLD = "Vendu"

BOOKED = "Réservé"
OUT = "Sorti"
RETURNED = "Rentré"
CANCELLED = "Annulé"

SOURCES = ("Quotation", "Sales Order", "Sales Invoice")
FIELDS = ("name", "unit", "item", "starts_on", "ends_on", "status", "customer", "source_type", "source_name")


def get_overlapping(start, end, units, ignore=(), for_update=False):
	"""Return the bookings of these units that share time with the period. Touching is allowed."""
	if not units:
		return []
	booking = frappe.qb.DocType("Rental Booking")
	query = (
		frappe.qb.from_(booking)
		.select(*[booking[field] for field in FIELDS])
		.where(booking.unit.isin(list(units)))
		.where(booking.status != CANCELLED)
		.where(booking.starts_on < get_datetime(end))
		.where(booking.ends_on > get_datetime(start))
		.orderby(booking.starts_on)
	)
	if names := [name for name in ignore if name]:
		query = query.where(booking.name.notin(names))
	if for_update:
		query = query.for_update()
	return query.run(as_dict=True)


def get_next_booking(units):
	"""Return a booking of these units that is not over, or None."""
	return frappe.db.get_value(
		"Rental Booking",
		{"unit": ["in", units], "status": ["in", (BOOKED, OUT)], "ends_on": [">", now_datetime()]},
		"name",
		order_by="starts_on",
	)


# Booking from a document


def get_quantities(doc):
	"""Return the number of objects of each item, without the services and the sold assets."""
	services = get_rental_groups()["services"]
	quantities = defaultdict(float)
	for row in doc.get("items") or []:
		if row.get("item_code") and row.get("item_group") not in services and not row.get("asset"):
			quantities[row.item_code] += flt(row.qty)
	return {item: ceil(quantity) for item, quantity in quantities.items() if quantity > 0}


def get_customer(doc):
	if doc.doctype != "Quotation":
		return doc.customer
	return doc.party_name if doc.quotation_to == "Customer" else None


def get_chain(doc):
	"""Return the document and those it comes from: a booking made on the quotation is still valid."""
	chain = [(doc.doctype, doc.name)]
	orders = [doc.name] if doc.doctype == "Sales Order" else []
	if doc.doctype == "Sales Invoice":
		orders = list({row.sales_order for row in doc.items if row.get("sales_order")})
		chain += [("Sales Order", name) for name in orders]
	if orders:
		quotations = frappe.get_all(
			"Sales Order Item",
			filters={"parent": ["in", orders], "prevdoc_docname": ["is", "set"]},
			pluck="prevdoc_docname",
			distinct=True,
		)
		chain += [("Quotation", name) for name in quotations]
	return chain


def get_bookings(doc):
	"""Return the active bookings of the document and of those it comes from."""
	bookings = []
	for source_type, source_name in get_chain(doc):
		bookings += frappe.get_all(
			"Rental Booking",
			filters={"source_type": source_type, "source_name": source_name, "status": ["!=", CANCELLED]},
			fields=FIELDS,
			order_by="unit",
		)
	return bookings


def get_quotation_bookings(doc, start, end):
	"""Return the bookings that the customer's quotations hold on the same period.

	ERPNext does not keep the quotation on an invoice made directly from it.
	"""
	customer = get_customer(doc)
	if doc.doctype != "Sales Invoice" or not customer or any(row.get("sales_order") for row in doc.items):
		return []
	return frappe.get_all(
		"Rental Booking",
		filters={
			"source_type": "Quotation",
			"customer": customer,
			"status": BOOKED,
			"item": ["in", list(get_quantities(doc))],
			"starts_on": ["<", get_datetime(end)],
			"ends_on": [">", get_datetime(start)],
		},
		fields=FIELDS,
		order_by="unit",
	)


def get_source(doctype, name):
	if doctype not in SOURCES:
		frappe.throw("Ce document ne peut pas réserver de matériel.")
	doc = frappe.get_doc(doctype, name)
	doc.check_permission("read")
	if doc.docstatus == 2 or doc.get("is_return"):
		frappe.throw("Ce document ne peut pas réserver de matériel.")
	return doc


@frappe.whitelist()
def get_booking_defaults(doctype, name):
	"""Return what the window of the button needs: the current period and the longest rental."""
	doc = get_source(doctype, name)
	bookings = get_bookings(doc)
	return {
		"start": min((row.starts_on for row in bookings), default=None),
		"end": max((row.ends_on for row in bookings), default=None),
		"count": len(bookings),
		"days": max((flt(row.get("rental_days")) for row in doc.items), default=1) or 1,
	}


@frappe.whitelist(methods=["POST"])
def book(doctype, name, start, end):
	"""Book the objects of a document for a period, or move those that it has already booked.

	What is free is booked, and the answer says what is missing. Calling it again is safe.
	"""
	doc = get_source(doctype, name)
	frappe.has_permission("Rental Booking", "create", throw=True)
	start, end = get_datetime(start), get_datetime(end)
	if not start or not end or end <= start:
		frappe.throw("Le retour doit être après le départ.")

	quantities = get_quantities(doc)
	units = defaultdict(list)
	for unit in frappe.get_all(
		"Rental Unit",
		filters={"item": ["in", list(quantities)]},
		fields=["name", "item", "status"],
		order_by="name",
	):
		units[unit.item].append(unit)

	current = get_bookings(doc)
	current += [row for row in get_quotation_bookings(doc, start, end) if row not in current]
	# The objects that have left or are back keep their booking
	fixed = [row for row in current if row.status in (OUT, RETURNED)]
	movable = [row for row in current if row.status == BOOKED]

	result = {"booked": [], "missing": [], "untracked": []}
	for item, quantity in quantities.items():
		if not units[item]:
			result["untracked"].append(item)
			continue
		needed = max(quantity - len([row for row in fixed if row.item == item]), 0)
		reusable = [row for row in movable if row.item == item]
		free = get_free_units(units[item], start, end, [row.name for row in reusable])
		# Keep the same objects when they are free
		free.sort(key=lambda unit: unit not in [row.unit for row in reusable])
		chosen = free[:needed]

		# First what keeps its object, so that no other booking takes it
		reusable.sort(key=lambda row: row.unit not in chosen)
		kept = [row for row in reusable if row.unit in chosen]
		others = [row for row in reusable if row.unit not in chosen]
		remaining = [unit for unit in chosen if unit not in [row.unit for row in kept]]
		for row in others[len(remaining) :]:
			frappe.delete_doc("Rental Booking", row.name, ignore_permissions=True)
		for row in kept:
			save_booking(doc, row.unit, start, end, row.name)
		for index, unit in enumerate(remaining):
			save_booking(doc, unit, start, end, others[index].name if index < len(others) else None)

		result["booked"] += chosen
		if len(chosen) < needed:
			result["missing"].append({"item": item, "quantity": needed - len(chosen)})

	# Items that are no longer on the document
	for row in movable:
		if row.item not in quantities:
			frappe.delete_doc("Rental Booking", row.name, ignore_permissions=True)
	return result


def get_free_units(units, start, end, ignore=()):
	names = [unit.name for unit in units if unit.status == IN_SERVICE]
	taken = {row.unit for row in get_overlapping(start, end, names, ignore)}
	return [name for name in names if name not in taken]


def save_booking(doc, unit, start, end, name=None):
	booking = frappe.get_doc("Rental Booking", name) if name else frappe.new_doc("Rental Booking")
	booking.update(
		{
			"unit": unit,
			"starts_on": start,
			"ends_on": end,
			"customer": get_customer(doc),
			"source_type": doc.doctype,
			"source_name": doc.name,
		}
	)
	# Checked in `book`; taking over the booking of a colleague is part of it
	booking.save(ignore_permissions=True)


def cancel_bookings(doc, method=None):
	"""on_cancel and on_trash of the documents: free the objects that have not left."""
	names = frappe.get_all(
		"Rental Booking",
		filters={"source_type": doc.doctype, "source_name": doc.name},
		fields=["name", "status"],
	)
	freed = 0
	for row in names:
		if method == "on_trash":
			if row.status in (OUT, RETURNED):
				# The history of the object stays
				frappe.db.set_value("Rental Booking", row.name, {"source_type": None, "source_name": None})
			else:
				frappe.delete_doc("Rental Booking", row.name, ignore_permissions=True)
		elif row.status == BOOKED:
			booking = frappe.get_doc("Rental Booking", row.name)
			booking.status = CANCELLED
			booking.save(ignore_permissions=True)
			freed += 1
	if freed:
		frappe.msgprint(f"{freed} réservation(s) de matériel annulée(s).", indicator="blue", alert=True)


# Fixed assets


def get_units_of_assets(doc):
	assets = [row.asset for row in doc.get("items") or [] if row.get("asset")]
	return assets and frappe.get_all("Rental Unit", filters={"asset": ["in", assets]}, pluck="name")


def check_asset_sale(doc, method=None):
	"""before_validate of Sales Invoice: say that a line sells an asset, as it looks like a rental."""
	assets = [row.asset for row in doc.get("items") or [] if row.get("asset")]
	if assets and doc.docstatus == 0 and not doc.get("is_return"):
		frappe.msgprint(
			f"Cette facture <b>vend</b> l'immobilisation {escape_html(', '.join(assets))}."
			" Pour la louer, utilisez l'article de location.",
			title="Vente d'une immobilisation",
			indicator="orange",
		)


def block_sale_of_booked_units(doc, method=None):
	"""before_submit of Sales Invoice."""
	units = get_units_of_assets(doc)
	if units and not doc.get("is_return") and (booking := get_next_booking(units)):
		frappe.throw(
			f"Ce matériel est encore réservé ({booking}). Annulez ou déplacez la réservation avant de le vendre."
		)


def follow_asset_sale(doc, method=None):
	"""on_submit and on_cancel of Sales Invoice: a sold asset can no longer be rented."""
	units = get_units_of_assets(doc)
	is_sold = (doc.docstatus == 1) != bool(doc.get("is_return"))
	for unit in units or []:
		if is_sold:
			invoice = doc.return_against if doc.get("is_return") else doc.name
			values = {"status": SOLD, "sales_invoice": invoice}
		else:
			values = {"status": IN_SERVICE, "sales_invoice": None}
		frappe.db.set_value("Rental Unit", unit, values)


@frappe.whitelist()
def get_unit_summary(unit):
	"""Return the figures shown at the top of a Rental Unit."""
	doc = frappe.get_doc("Rental Unit", unit)
	doc.check_permission("read")
	bookings = frappe.get_all(
		"Rental Booking",
		filters={"unit": unit, "status": ["in", (BOOKED, OUT, RETURNED)]},
		fields=["starts_on", "ends_on"],
		order_by="starts_on",
	)
	now = now_datetime()
	past = sum(
		(min(row.ends_on, now) - row.starts_on).total_seconds() for row in bookings if row.starts_on < now
	)
	summary = {
		"days_rented": round(past / 86400, 1),
		"next_start": next((row.starts_on for row in bookings if row.starts_on >= now), None),
		"asset": None,
	}
	if doc.asset and frappe.has_permission("Asset", "read", doc.asset):
		asset = frappe.get_doc("Asset", doc.asset)
		summary["asset"] = {
			"status": asset.status,
			"docstatus": asset.docstatus,
			"item_code": asset.item_code,
			"company": asset.company,
			"cost": flt(asset.gross_purchase_amount),
			"value": 0 if asset.status == "Sold" else flt(asset.get_value_after_depreciation()),
			"currency": frappe.get_cached_value("Company", asset.company, "default_currency"),
		}
	return summary
