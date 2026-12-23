// "Réserver le matériel" on Quotation, Sales Order and Sales Invoice, see booking.py.

(() => {
	const DOCTYPES = ["Quotation", "Sales Order", "Sales Invoice"];

	// Each of the three forms loads this file, but handlers must be added only once per page load
	frappe.provide("equipment_rental.booking");
	if (equipment_rental.booking.open_dialog) return;

	const DATETIME = "YYYY-MM-DD HH:mm:ss";
	// 3 days from Friday morning end on Sunday evening
	const get_end = (start, days) =>
		moment(start)
			.add(Math.max(Math.ceil(days), 1) - 1, "days")
			.set({ hour: 20, minute: 0, second: 0 })
			.format(DATETIME);

	equipment_rental.booking.open_dialog = async (frm) => {
		const args = { doctype: frm.doc.doctype, name: frm.doc.name };
		const { message } = await frappe.call("equipment_rental.booking.get_booking_defaults", args);
		const tomorrow = moment().add(1, "days").set({ hour: 8, minute: 0, second: 0 }).format(DATETIME);
		const start = message.start || tomorrow;

		const dialog = new frappe.ui.Dialog({
			title: message.count ? "Déplacer la réservation" : "Réserver le matériel",
			fields: [
				{
					fieldname: "start",
					fieldtype: "Datetime",
					label: "Départ",
					reqd: 1,
					default: start,
					onchange() {
						const value = dialog.get_value("start");
						const end = dialog.get_value("end");
						if (value && (!end || end <= value)) dialog.set_value("end", get_end(value, message.days));
					},
				},
				{
					fieldname: "end",
					fieldtype: "Datetime",
					label: "Retour",
					reqd: 1,
					default: message.end || get_end(start, message.days),
				},
			],
			primary_action_label: message.count ? "Déplacer" : "Réserver",
			async primary_action({ start, end }) {
				const answer = await frappe.call({
					method: "equipment_rental.booking.book",
					type: "POST",
					args: { ...args, start, end },
					freeze: true,
				});
				dialog.hide();
				show_result(answer.message);
			},
		});
		dialog.show();
	};

	const show_result = ({ booked, missing, untracked }) => {
		const escape = frappe.utils.escape_html;
		const lines = [`<b>Réservé :</b> ${booked.map(escape).join(", ") || "rien"}`];
		missing.forEach(({ item, quantity }) => lines.push(`<b>Manque :</b> ${quantity} × ${escape(item)}`));
		if (untracked.length) {
			lines.push(`Sans objet enregistré, donc non suivi : ${untracked.map(escape).join(", ")}`);
		}
		frappe.msgprint({
			title: missing.length ? "Il manque du matériel" : "Réservation du matériel",
			message: lines.join("<br>"),
			indicator: missing.length ? "red" : "green",
		});
	};

	const refresh = (frm) => {
		if (frm.is_new() || frm.doc.docstatus === 2 || frm.doc.is_return) return;
		if (!frappe.model.can_create("Rental Booking")) return;
		frm.add_custom_button("Réserver le matériel", () => equipment_rental.booking.open_dialog(frm));
	};
	DOCTYPES.forEach((doctype) => frappe.ui.form.on(doctype, { refresh }));
})();
