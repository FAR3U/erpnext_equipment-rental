"""Rental Settings: what differs from one company to another. The same values go to the browser (boot)."""

import frappe

SETTINGS = "Rental Settings"

# Used while the settings are empty, and copied into them when the app is installed.
# (days, coefficient). Between two points, the coefficient follows a straight line.
# After 30 days: + 8 every 30 days. The last point keeps this exact for a year, as 8 / 30 has no end.
DEFAULT_POINTS = ((1, 1), (5, 3), (16, 5.75), (19, 6.35), (30, 8), (360, 96))
DEFAULT_EXTRA_DAY = 0.267
DEFAULT_SERVICE_GROUPS = ("Service", "Services", "Main d'oeuvre", "Labor")
DEFAULT_CONSUMABLE_GROUPS = ("Consommable", "Consommables", "Vente", "Sales")
DEFAULT_PRICE_LIST = "Standard Renting"


def load():
	return frappe.get_cached_doc(SETTINGS)


def get_pricing():
	"""Return what the calculation needs: the points in order, the extra day and the service groups."""
	settings = load()
	points = sorted((row.days, row.coefficient) for row in settings.get("coefficients") or [])
	return {
		"points": [list(point) for point in points or DEFAULT_POINTS],
		"extra_day": (settings.get("extra_day") or 0) if points else DEFAULT_EXTRA_DAY,
		"service_groups": get_rental_groups()["services"],
	}


def get_rental_groups():
	"""Return the item groups that are not equipment. Also called by the print formats."""
	settings = load()
	return {
		"services": get_groups(settings, "service_groups", DEFAULT_SERVICE_GROUPS),
		"consumables": get_groups(settings, "consumable_groups", DEFAULT_CONSUMABLE_GROUPS),
	}


def get_groups(settings, field, default):
	return [row.item_group for row in settings.get(field) or []] or list(default)


def get_price_list():
	return load().get("price_list") or DEFAULT_PRICE_LIST


def extend_bootinfo(bootinfo):
	bootinfo.equipment_rental = get_pricing()
