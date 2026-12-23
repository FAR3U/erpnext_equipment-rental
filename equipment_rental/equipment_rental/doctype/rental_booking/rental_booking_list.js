frappe.listview_settings["Rental Booking"] = {
	get_indicator(doc) {
		const colors = { Réservé: "blue", Sorti: "orange", Rentré: "gray", Maintenance: "red", Annulé: "gray" };
		return [doc.status, colors[doc.status], `status,=,${doc.status}`];
	},
};
