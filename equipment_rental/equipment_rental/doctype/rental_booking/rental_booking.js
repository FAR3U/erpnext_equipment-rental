frappe.ui.form.on("Rental Booking", {
	setup(frm) {
		frm.set_query("unit", () => ({ filters: { status: ["!=", "Vendu"] } }));
	},

	refresh(frm) {
		if (frm.is_new()) return;
		const next = { Réservé: ["Noter la sortie", "Sorti"], Sorti: ["Noter le retour", "Rentré"] };
		const [label, status] = next[frm.doc.status] || [];
		if (label) {
			frm.add_custom_button(label, async () => {
				await frm.set_value("status", status);
				frm.save();
			});
		}
	},
});
