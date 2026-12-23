frappe.ui.form.on("Asset", {
	async refresh(frm) {
		if (frm.is_new() || frm.doc.docstatus === 2 || !frappe.model.can_read("Rental Unit")) return;
		const name = frm.doc.name;

		const units = await frappe.db.get_list("Rental Unit", { filters: { asset: name }, limit: 1 });
		if (frm.doc.name !== name) return;

		if (units.length) {
			frm.add_custom_button("Voir la location", () => {
				frappe.set_route("List", "Rental Unit", "List", { asset: name });
			});
		} else if (frappe.model.can_create("Rental Unit") && frm.doc.status !== "Sold") {
			frm.add_custom_button("Mettre en location", () => {
				frappe.new_doc("Rental Unit", { asset: name, unit_code: frm.doc.asset_name });
			});
		}
	},
});
