frappe.ui.form.on("Rental Unit", {
	setup(frm) {
		// The item of the asset would sell the asset on the invoice
		frm.set_query("item", () => ({ filters: { is_fixed_asset: 0, is_sales_item: 1 } }));
		frm.set_query("asset", () => ({ filters: { docstatus: ["!=", 2] } }));
	},

	async refresh(frm) {
		if (frm.is_new()) return;
		const name = frm.doc.name;

		frm.add_custom_button("Calendrier", () => {
			frappe.route_options = { unit: name };
			frappe.set_route("List", "Rental Booking", "Calendar", "default");
		});
		if (frm.doc.status === "En service") {
			frm.add_custom_button("Réserver", () => frappe.new_doc("Rental Booking", { unit: name }));
		}

		const { message } = await frappe.call("equipment_rental.booking.get_unit_summary", { unit: name });
		// The user may have opened another unit in the meantime
		if (frm.doc.name !== name) return;
		show_summary(frm, message);
		if (message.asset) add_sell_button(frm, message.asset);
	},
});

function show_summary(frm, summary) {
	frm.dashboard.clear_headline();
	const parts = [`Loué ${summary.days_rented} jour(s) au total`];
	if (summary.next_start) {
		parts.push(`prochaine sortie le ${frappe.datetime.str_to_user(summary.next_start)}`);
	}
	if (summary.asset) {
		const { cost, value, currency } = summary.asset;
		parts.push(`acheté ${format_currency(cost, currency)}`);
		parts.push(`valeur nette ${format_currency(value, currency)}`);
	}
	frm.dashboard.set_headline(parts.join(" · "));
}

function add_sell_button(frm, asset) {
	const cannot_be_sold = ["Sold", "Scrapped", "Capitalized", "Draft"].includes(asset.status);
	if (asset.docstatus !== 1 || cannot_be_sold || !frappe.model.can_create("Sales Invoice")) return;

	// Same draft invoice as the "Sell Asset" button of the asset
	frm.add_custom_button("Vendre", async () => {
		const { message } = await frappe.call({
			method: "erpnext.assets.doctype.asset.asset.make_sales_invoice",
			args: { asset: frm.doc.asset, item_code: asset.item_code, company: asset.company },
			freeze: true,
		});
		const [invoice] = frappe.model.sync(message);
		frappe.set_route("Form", invoice.doctype, invoice.name);
	});
}
