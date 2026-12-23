frappe.listview_settings["Rental Unit"] = {
	get_indicator(doc) {
		const colors = { "En service": "green", "Hors service": "red", Vendu: "gray" };
		return [doc.status, colors[doc.status], `status,=,${doc.status}`];
	},
};
