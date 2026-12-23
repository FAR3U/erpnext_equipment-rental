import frappe

from equipment_rental import settings


def after_install():
	"""Create the rental price list, and fill in the settings so that they can be read and changed."""
	if not frappe.db.exists("Price List", settings.DEFAULT_PRICE_LIST):
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": settings.DEFAULT_PRICE_LIST,
				"currency": frappe.db.get_default("currency") or "EUR",
				"selling": 1,
				"enabled": 1,
			}
		).insert(ignore_permissions=True)

	doc = frappe.get_doc(settings.SETTINGS)
	if doc.get("coefficients"):
		return
	doc.price_list = settings.DEFAULT_PRICE_LIST
	doc.extra_day = settings.DEFAULT_EXTRA_DAY
	for days, coefficient in settings.DEFAULT_POINTS:
		doc.append("coefficients", {"days": days, "coefficient": coefficient})
	for field, groups in (
		("service_groups", settings.DEFAULT_SERVICE_GROUPS),
		("consumable_groups", settings.DEFAULT_CONSUMABLE_GROUPS),
	):
		for group in groups:
			if frappe.db.exists("Item Group", group):
				doc.append(field, {"item_group": group})
	doc.save(ignore_permissions=True)


def set_price_list_currency(args=None):
	"""Give the rental price list the currency chosen on the setup screen.

	The app can be installed before that screen, when the currency is still the one ERPNext starts with.
	"""
	name = settings.DEFAULT_PRICE_LIST
	currency = frappe.db.get_default("currency")
	if not currency or frappe.db.exists("Item Price", {"price_list": name}):
		return
	if frappe.db.get_value("Price List", name, "currency") not in (None, currency):
		price_list = frappe.get_doc("Price List", name)
		price_list.currency = currency
		price_list.save(ignore_permissions=True)
