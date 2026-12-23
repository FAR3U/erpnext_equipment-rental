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
