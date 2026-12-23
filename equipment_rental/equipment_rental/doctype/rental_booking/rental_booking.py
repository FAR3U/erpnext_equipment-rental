import frappe
from frappe.model.document import Document
from frappe.utils import format_datetime, get_datetime, now_datetime

from equipment_rental.booking import CANCELLED, IN_SERVICE, OUT, RETURNED, get_overlapping

COLORS = {
	"Réservé": "#4299e1",
	"Sorti": "#ed8936",
	"Rentré": "#a0aec0",
	"Maintenance": "#e53e3e",
	"Annulé": "#e2e8f0",
}


class RentalBooking(Document):
	def validate(self):
		before = self.get_doc_before_save()
		if self.status == RETURNED and before and before.status != RETURNED:
			# The object is free again as soon as it is back
			now = now_datetime().replace(microsecond=0)
			if get_datetime(self.starts_on) < now < get_datetime(self.ends_on):
				self.ends_on = now

		if get_datetime(self.ends_on) <= get_datetime(self.starts_on):
			frappe.throw("Le retour doit être après le départ.")
		if self.status != CANCELLED:
			self.check_unit(before)

		self.color = COLORS[self.status]
		self.title = f"{self.unit} - {self.customer or self.status}"

	def check_unit(self, before):
		"""Refuse two bookings of one object at the same time, even when two users save together."""
		unit_status = frappe.db.get_value("Rental Unit", self.unit, "status", for_update=True)
		is_new_use = not before or before.unit != self.unit or before.status == CANCELLED
		if is_new_use and self.status != RETURNED and unit_status != IN_SERVICE:
			if not (self.status == "Maintenance" and unit_status == "Hors service"):
				frappe.throw(f"{self.unit} ne peut pas être réservé : {unit_status}.")

		others = get_overlapping(
			self.starts_on, self.ends_on, [self.unit], ignore=[self.name], for_update=True
		)
		if others:
			other = others[0]
			frappe.throw(
				f"{self.unit} est déjà pris du {format_datetime(other.starts_on)} au {format_datetime(other.ends_on)}"
				f" ({other.name}, {frappe.utils.escape_html(other.customer or other.status)})."
			)

	def on_update(self):
		if self.status == OUT and get_datetime(self.starts_on) > now_datetime():
			frappe.msgprint(
				f"{self.unit} est noté sorti avant la date de départ.", indicator="orange", alert=True
			)
