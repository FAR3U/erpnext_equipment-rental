app_name = "equipment_rental"
app_title = "Equipment Rental"
app_publisher = "equipment_rental contributors"
app_description = "Rental prices, print formats and catalog for ERPNext"
app_email = ""
app_license = "GNU General Public License (v3)"

required_apps = ["frappe/erpnext", "scopen-coop/erpnext_france"]

after_install = "equipment_rental.install.after_install"
setup_wizard_success = "equipment_rental.install.set_price_list_currency"

extend_bootinfo = "equipment_rental.settings.extend_bootinfo"
jinja = {
	"methods": [
		"equipment_rental.settings.get_rental_groups",
		"equipment_rental.rental.get_coefficient_summary",
	]
}

doctype_js = {
	"Asset": "public/js/asset.js",
	"Item": "public/js/item.js",
	"Quotation": ["public/js/rental.js", "public/js/booking.js"],
	"Sales Invoice": ["public/js/rental.js", "public/js/booking.js"],
	"Sales Order": ["public/js/rental.js", "public/js/booking.js"],
}

doc_events = {
	"Quotation": {
		"before_validate": "equipment_rental.rental.check_rental_prices",
		"on_cancel": "equipment_rental.booking.cancel_bookings",
		"on_trash": "equipment_rental.booking.cancel_bookings",
	},
	"Sales Order": {
		"before_validate": "equipment_rental.rental.check_rental_prices",
		"on_cancel": "equipment_rental.booking.cancel_bookings",
		"on_trash": "equipment_rental.booking.cancel_bookings",
	},
	"Sales Invoice": {
		"before_validate": [
			"equipment_rental.rental.check_rental_prices",
			"equipment_rental.booking.check_asset_sale",
		],
		"before_submit": "equipment_rental.booking.block_sale_of_booked_units",
		"on_submit": "equipment_rental.booking.follow_asset_sale",
		"on_cancel": [
			"equipment_rental.booking.follow_asset_sale",
			"equipment_rental.booking.cancel_bookings",
		],
		"on_trash": "equipment_rental.booking.cancel_bookings",
	},
}

# Every migrate resets these records to the version in the fixtures folder. After changing one on a
# site, save it in the app with: bench --site <site> export-fixtures --app equipment_rental
fixtures = [
	{"dt": "Role", "filters": [["name", "in", ("Catalogue Site Web",)]]},
	{
		"dt": "Custom Field",
		"filters": [
			[
				"name",
				"in",
				(
					"Quotation-rental_days",
					"Quotation-rental_discount",
					"Quotation Item-rental_days",
					"Quotation Item-rental_base_rate",
					"Sales Invoice-rental_days",
					"Sales Invoice-rental_discount",
					"Sales Invoice Item-rental_days",
					"Sales Invoice Item-rental_base_rate",
					"Sales Order Item-rental_days",
					"Sales Order Item-rental_base_rate",
				),
			]
		],
	},
	{
		"dt": "Print Format",
		"filters": [
			[
				"name",
				"in",
				("Devis Location", "Facture Location", "Facture Location Compacte"),
			]
		],
	},
]
