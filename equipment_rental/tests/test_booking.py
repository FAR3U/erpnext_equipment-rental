"""Tests of the bookings that need no database. The others are in test_on_site.py."""

import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from equipment_rental import booking, settings

APP = Path(__file__).parent.parent


class Row(SimpleNamespace):
	def get(self, key, default=None):
		return getattr(self, key, default)


class TestQuantities(unittest.TestCase):
	def test_objects_to_book(self):
		rows = [
			Row(item_code="SM58", item_group="Son", qty=2),
			Row(item_code="SM58", item_group="Son", qty=1.5),
			Row(item_code="Tech", item_group="Services", qty=1),
			Row(item_code="Console", item_group="Son", qty=1, asset="ASSET-1"),
			Row(item_code="Free text", item_group="Son", qty=0),
			Row(item_name="No item", item_group="Son", qty=1),
		]
		with patch.object(settings, "load", return_value={}):
			self.assertEqual(booking.get_quantities(Row(items=rows)), {"SM58": 4})

	def test_customer_of_a_quotation_for_a_lead(self):
		quotation = Row(doctype="Quotation", quotation_to="Lead", party_name="LEAD-1")
		self.assertIsNone(booking.get_customer(quotation))
		quotation.quotation_to = "Customer"
		self.assertEqual(booking.get_customer(quotation), "LEAD-1")


class TestDoctypes(unittest.TestCase):
	def test_statuses_are_those_of_the_code(self):
		def get_statuses(name):
			path = APP / "equipment_rental" / "doctype" / name / f"{name}.json"
			fields = json.loads(path.read_text(encoding="utf-8"))["fields"]
			return next(field for field in fields if field["fieldname"] == "status")["options"].split("\n")

		self.assertLessEqual({booking.IN_SERVICE, booking.SOLD}, set(get_statuses("rental_unit")))
		used = {booking.BOOKED, booking.OUT, booking.RETURNED, booking.CANCELLED}
		self.assertLessEqual(used, set(get_statuses("rental_booking")))
