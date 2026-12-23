"""Rental prices: base price of one day x a coefficient that depends on the number of days.

The form does the calculation (public/js/rental.js). This module checks the result when a draft is
saved, because a quick save, an import or a slow connection can store the price of one day, or the
price for the previous number of days.
"""

from html import escape
from itertools import pairwise
from math import floor

import frappe
from frappe import _
from frappe.utils import flt, fmt_money

from equipment_rental.settings import get_pricing

# Set by ERPNext when a row is created from a row of another document
SOURCE_ROW_FIELDS = ("quotation_item", "so_detail", "dn_detail", "sales_invoice_item", "pos_invoice_item")


def get_coefficient(days, pricing=None):
	"""Return the coefficient, on the line between the two nearest points of the settings.

	A half day after the first day is free: 2.5 days have the coefficient of 2 days.
	"""
	pricing = pricing or get_pricing()
	points = pricing["points"]
	days = flt(days)
	first_day, first = points[0]
	last_day, last = points[-1]
	if days < first_day:
		return round(first * days / first_day, 4)
	days = floor(days)
	if days >= last_day:
		return round(last + (days - last_day) * pricing["extra_day"], 4)

	for (start, lower), (end, upper) in pairwise(points):
		if days < end:
			return round(lower + (upper - lower) * (days - start) / (end - start), 4)


def get_factor(row):
	"""Return what the base price is multiplied by. Services are charged for every day."""
	pricing = get_pricing()
	days = flt(row.get("rental_days"))
	return days if row.get("item_group") in pricing["service_groups"] else get_coefficient(days, pricing)


def get_coefficient_summary(doc):
	"""Return one line per number of days, for the print formats."""
	pricing = get_pricing()
	days = {
		flt(row.get("rental_days"))
		for row in doc.get("items") or []
		if row.get("item_group") not in pricing["service_groups"] and flt(row.get("rental_days")) > 1
	}
	return [
		f"Coef appliqué pour {number:g} jours de location : {get_coefficient(number, pricing):g}".replace(
			".", ","
		)
		for number in sorted(days)
	]


def get_expected_price(row):
	return flt(row.get("rental_base_rate")) * get_factor(row)


def is_price_for(row, price):
	"""True if `price` is the calculated price, apart from rounding.

	The base price is stored rounded to the cent, and the factor multiplies that rounding.
	"""
	return abs(get_expected_price(row) - flt(price)) <= 0.01 + 0.005 * get_factor(row) + 1e-6


def check_rental_prices(doc, method=None):
	"""before_validate of Quotation, Sales Order and Sales Invoice.

	Replace a price that is evidently outdated. Any other difference is taken as the user's own
	price: it is kept, and shown in a message.
	"""
	if doc.docstatus != 0 or doc.get("is_return") or doc.get("is_consolidated"):
		return

	previous_doc = doc.get_doc_before_save()
	previous_rows = {row.name: row for row in previous_doc.get("items") or []} if previous_doc else {}

	corrected, different, short = [], [], []
	for row in doc.get("items") or []:
		if 0 < flt(row.get("rental_days")) < 1:
			short.append(describe_days(row))
		if not is_rental_row(row):
			continue
		if not row.get("item_group") and row.get("item_code"):
			# Import or API: ERPNext fills it in later, but services are not priced like equipment
			row.item_group = frappe.get_cached_value("Item", row.item_code, "item_group")
		if is_price_for(row, row.price_list_rate):
			continue

		expected = flt(get_expected_price(row), row.precision("price_list_rate"))
		if row.price_list_rate is None:
			# Import or API: ERPNext would then fill in the price of one day. A rate already given is kept.
			if not flt(row.get("rate")):
				row.price_list_rate = expected
				if follows_price_list_rate(row):
					set_rate(row)
		elif is_outdated(doc, row, previous_rows.get(row.name)) and follows_price_list_rate(row):
			corrected.append(describe(doc, row, expected))
			row.price_list_rate = expected
			set_rate(row)
		else:
			different.append(describe(doc, row, expected))

	if corrected:
		show(
			_("Prix de location recalculés selon le nombre de jours :"),
			corrected,
			alert=True,
			indicator="blue",
		)
	if different:
		show(
			_("Ces prix diffèrent du calcul de location. Ils ont été conservés :"),
			different,
			title=_("Prix de location à vérifier"),
			indicator="orange",
		)
	if short:
		show(
			_("Location de moins d'un jour : vérifiez que c'est voulu. Le document est bien enregistré :"),
			short,
			title=_("Durée de location à vérifier"),
			indicator="orange",
		)


def set_rate(row):
	rate = flt(row.price_list_rate) * (1 - flt(row.discount_percentage) / 100)
	row.rate = flt(rate, row.precision("rate"))


def is_rental_row(row):
	return (
		flt(row.get("rental_base_rate")) > 0
		and flt(row.get("rental_days")) > 0
		and not row.get("pricing_rules")
		and not row.get("is_free_item")
		and not row.get("pos_invoice")
		# The sale of a fixed asset
		and not row.get("asset")
	)


def is_outdated(doc, row, previous):
	"""True if the price is certainly left over from before the last change of days or base price."""
	price = row.price_list_rate
	is_base_price = abs(flt(price) - flt(row.rental_base_rate)) <= 0.01

	if not previous:
		# The price of a copied row was accepted in the source document
		is_copied = doc.get("amended_from") or any(row.get(field) for field in SOURCE_ROW_FIELDS)
		return is_base_price and not is_copied

	changed = any(
		flt(row.get(field)) != flt(previous.get(field)) for field in ("rental_days", "rental_base_rate")
	)
	if not changed:
		return False

	if abs(flt(price) - flt(previous.get("price_list_rate"))) <= 0.01:
		# The price did not follow the change. It did not follow the calculation before either if manual.
		return is_price_for(previous, price)
	return is_base_price


def follows_price_list_rate(row):
	"""False if the user typed the final rate, or added a margin or a discount amount."""
	if flt(row.get("margin_rate_or_amount")):
		return False
	if not flt(row.get("rate")):
		return not flt(row.get("discount_amount")) or flt(row.discount_percentage) == 100
	rate = flt(row.price_list_rate) * (1 - flt(row.discount_percentage) / 100)
	return abs(flt(row.rate) - rate) <= 0.011


def describe(doc, row, expected):
	return _("Ligne {0}, {1} : {2} pour {3} jour(s), prix calculé {4}").format(
		row.idx,
		escape(str(row.get("item_name") or row.get("item_code") or "")),
		fmt_money(flt(row.price_list_rate), currency=doc.get("currency")),
		f"{flt(row.rental_days):g}".replace(".", ","),
		fmt_money(expected, currency=doc.get("currency")),
	)


def describe_days(row):
	return _("Ligne {0}, {1} : {2} jour").format(
		row.idx,
		escape(str(row.get("item_name") or row.get("item_code") or "")),
		f"{flt(row.rental_days):g}".replace(".", ","),
	)


def show(heading, lines, **kwargs):
	frappe.msgprint("<br>".join([heading, *lines]), **kwargs)
