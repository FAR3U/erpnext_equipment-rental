import frappe
from frappe.model.document import Document


class RentalSettings(Document):
	def validate(self):
		days = [row.days for row in self.coefficients]
		if len(set(days)) < len(days):
			frappe.throw("Deux lignes de coefficients ont le même nombre de jours.")
		if any(row.days < 1 or row.coefficient <= 0 for row in self.coefficients):
			frappe.throw("Les jours et les coefficients doivent être positifs.")
		self.coefficients.sort(key=lambda row: row.days)
		for index, row in enumerate(self.coefficients, start=1):
			row.idx = index

	def on_update(self):
		# The browser receives the settings when the page loads
		frappe.clear_cache()
