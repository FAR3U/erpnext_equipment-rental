frappe.views.calendar["Rental Booking"] = {
	field_map: {
		start: "starts_on",
		end: "ends_on",
		id: "name",
		title: "title",
		allDay: "allDay",
	},
	gantt: true,
	filters: [
		{ fieldtype: "Link", fieldname: "unit", options: "Rental Unit", label: "Objet" },
		{ fieldtype: "Link", fieldname: "item", options: "Item", label: "Article" },
	],
	get_events_method: "frappe.desk.calendar.get_events",
};
