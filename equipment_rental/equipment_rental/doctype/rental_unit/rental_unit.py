import frappe
from frappe.model.document import Document

from equipment_rental.booking import SOLD, get_next_booking


class RentalUnit(Document):
	def before_insert(self):
		self.link_asset_of_the_same_name()

	def validate(self):
		if frappe.db.get_value("Item", self.item, "is_fixed_asset"):
			frappe.throw(
				"L'article loué ne doit pas être celui de l'immobilisation : le facturer vendrait l'immobilisation."
				" Créez un article normal pour la location."
			)
		if self.asset and frappe.db.get_value("Asset", self.asset, "docstatus") == 2:
			frappe.throw(f"L'immobilisation {self.asset} est annulée.")
		if self.status == SOLD and not self.is_new() and (booking := get_next_booking([self.name])):
			frappe.throw(f"{self.name} est encore réservé : {booking}.")

	def link_asset_of_the_same_name(self):
		"""For imports: ERPNext numbers the assets itself, so a file of objects cannot name them."""
		if self.asset:
			return
		assets = frappe.get_all(
			"Asset",
			filters={
				"asset_name": self.unit_code,
				"docstatus": 1,
				"status": ["not in", ["Sold", "Scrapped", "Capitalized"]],
			},
			pluck="name",
		)
		if len(assets) == 1 and not frappe.db.exists("Rental Unit", {"asset": assets[0]}):
			self.asset = assets[0]
