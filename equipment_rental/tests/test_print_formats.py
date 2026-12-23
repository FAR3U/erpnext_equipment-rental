import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from jinja2.sandbox import SandboxedEnvironment

from equipment_rental import rental, settings

FIXTURES = Path(__file__).parent.parent / "fixtures"


def setUpModule():
	patcher = patch.object(settings, "load", return_value={})
	patcher.start()
	unittest.addModuleCleanup(patcher.stop)


class Row(SimpleNamespace):
	def get(self, key, default=None):
		return getattr(self, key, default)

	def get_formatted(self, key):
		value = self.get(key)
		return f"{value:.2f} €" if isinstance(value, (int, float)) else (value or "")


class TestPrintFormats(unittest.TestCase):
	@classmethod
	def setUpClass(cls):
		docs = json.loads((FIXTURES / "print_format.json").read_text(encoding="utf-8"))
		cls.formats = {doc["name"]: doc["html"] for doc in docs}

	def render(self, html, bank=None, company=None, **kwargs):
		values = {
			"item_code": "X",
			"item_name": "X",
			"item_group": "Services",
			"description": None,
			"qty": 1.0,
			"rental_days": 1.0,
			"rental_base_rate": 0.0,
			"price_list_rate": 0.0,
			"discount_percentage": 0.0,
			"rate": 0.0,
			"amount": 0.0,
		}
		item = Row(**{**values, **kwargs.pop("item")})
		doc = Row(
			**{
				"doctype": "Sales Invoice",
				"name": "F-TEST",
				"company": "Test",
				"customer": "C",
				"company_address": None,
				"items": [item],
				"taxes": [],
				"discount_amount": 0.0,
				"grand_total": 1.0,
				**kwargs,
			}
		)
		values = {
			"Bank Account": bank,
			"Legal Form": "SAS, société par actions simplifiée",
			"Customer": "98765432100017",
		}
		frappe = SimpleNamespace(
			get_doc=lambda *args: Row(**{"legal_form": None, "capital": None, **(company or {})}),
			db=SimpleNamespace(get_value=lambda doctype, *args, **kwargs: values[doctype]),
		)
		return (
			SandboxedEnvironment()
			.from_string(html)
			.render(
				doc=doc,
				frappe=frappe,
				letter_head="",
				get_rental_groups=settings.get_rental_groups,
				get_coefficient_summary=rental.get_coefficient_summary,
			)
		)

	def test_unit_price_falls_back_on_the_first_non_zero_amount(self):
		cases = (
			({"rental_base_rate": 490.0, "price_list_rate": 980.0, "rate": 735.0}, "490.00 €"),
			({"price_list_rate": 65.0, "rate": 60.0}, "65.00 €"),
			({"rate": 350.0}, "350.00 €"),
		)
		for name, html in self.formats.items():
			for group in ("Services", "Backline"):
				for item, expected in cases:
					with self.subTest(format=name, group=group, item=item):
						page = self.render(html, item={"item_group": group, **item})
						self.assertIn(
							f'text-right">{expected}</td>', "".join(page.split("\n")).replace("  ", "")
						)

	def test_consumable_price_falls_back_on_the_rate(self):
		for name, html in self.formats.items():
			with self.subTest(format=name):
				self.assertIn("12.00 €", self.render(html, item={"item_group": "Consommable", "rate": 12.0}))

	def test_discount_is_printed_exactly(self):
		for name, html in self.formats.items():
			for group in ("Services", "Backline", "Consommable"):
				for value, expected in ((27.5, ">27.5%<"), (20.0, ">20%<"), (100.0, ">100%<")):
					with self.subTest(format=name, group=group, value=value):
						item = {"item_group": group, "discount_percentage": value, "rate": 1.0}
						self.assertIn(expected, self.render(html, item=item))

	def test_invoice_discount_is_shown_without_line_discount(self):
		for name, html in self.formats.items():
			with self.subTest(format=name):
				item = {"price_list_rate": 100.0, "rate": 100.0, "amount": 100.0}
				self.assertIn("Remise supplémentaire", self.render(html, item=item, discount_amount=10.0))
				self.assertNotIn("Remise supplémentaire", self.render(html, item=item))

	def test_bank_details_come_from_the_bank_account(self):
		bank = Row(bank="Test Bank", iban="FR7630006000011234567890189", swift_number="TESTFRPP")
		for name, html in self.formats.items():
			with self.subTest(format=name):
				page = self.render(html, item={}, bank=bank)
				for expected in ("Test Bank", "FR76 3000 6000 0112 3456 7890 189", "TESTFRPP"):
					self.assertIn(expected, page)
				page = self.render(html, item={}, bank=Row(bank="Test Bank", iban=None, swift_number=None))
				self.assertNotIn("Coordonnées Bancaires", page)
				self.assertEqual(page.count("<div"), page.count("</div>"))

	def test_legal_form_and_capital_come_from_the_company(self):
		for name, html in self.formats.items():
			with self.subTest(format=name):
				page = self.render(html, item={}, company={"legal_form": "5710", "capital": 1000.0})
				self.assertIn("SAS au capital de 1000.00 €", page)
				self.assertNotIn("au capital de", self.render(html, item={}))

	def test_customer_siret_and_coefficient_are_printed(self):
		for name, html in self.formats.items():
			with self.subTest(format=name):
				page = self.render(html, item={"item_group": "Backline", "rental_days": 3.0})
				self.assertIn("SIRET : 98765432100017", page)
				self.assertIn("Coef appliqué pour 3 jours de location : 2", page)

	def test_legal_reference(self):
		for html in self.formats.values():
			self.assertIn("Art. L441-10 du code de commerce", html)
			self.assertNotIn("L441-6", html)
