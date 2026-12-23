// Rental prices on Quotation, Sales Order and Sales Invoice.
// The price is the base price of one day x a coefficient that depends on the number of days.
// The coefficients and the service groups come from Rental Settings (settings.py).
// rental.py checks the result when a draft is saved.

frappe.provide("equipment_rental.rental");

(() => {
	const rental = equipment_rental.rental;

	// Each of the three forms loads this file, but handlers must be added only once per page load.
	if (rental.get_coefficient) return;

	const pricing = frappe.boot.equipment_rental;
	// Just after the installation, until the page is loaded again. The server still checks the prices.
	if (!pricing) return;

	const DAYS = "rental_days";
	const BASE = "rental_base_rate";
	const DISCOUNT = "rental_discount";

	const round = (value) => Math.round(value * 10000) / 10000;
	const is_service = (row) => pricing.service_groups.includes(row.item_group);

	// Rows copied from another document. Without a base price, their price already includes the days.
	const is_copied = (row) => Boolean(row.quotation_item || row.so_detail || row.dn_detail);

	// Row name -> number of days that its price includes, for copied rows without a base price
	const days_in_price = {};
	const row_timers = {};
	// Rows whose item has just changed: until the new price arrives, they hold the previous item's price
	const waiting_for_price = new Set();

	// The coefficient is on the line between the two nearest points. Same calculation as rental.py.
	// A half day after the first day is free: 2.5 days have the coefficient of 2 days.
	rental.get_coefficient = (days) => {
		const { points, extra_day } = pricing;
		const [first_day, first] = points[0];
		const [last_day, last] = points[points.length - 1];
		if (days < first_day) return round((first * days) / first_day);
		days = Math.floor(days);
		if (days >= last_day) return round(last + (days - last_day) * extra_day);

		const next = points.findIndex(([day]) => days < day);
		const [start, lower] = points[next - 1];
		const [end, upper] = points[next];
		return round(lower + ((upper - lower) * (days - start)) / (end - start));
	};

	const get_factor = (row, days) => (is_service(row) ? days : rental.get_coefficient(days));

	const get_base = (row) => {
		if (row[BASE]) return row[BASE];
		if (waiting_for_price.has(row.name)) return 0;
		if (!(row.price_list_rate > 0)) return 0;
		if (!is_copied(row)) return row.price_list_rate;

		const days = days_in_price[row.name];
		return days ? row.price_list_rate / get_factor(row, days) : 0;
	};

	const apply_price = (frm, cdt, cdn) => {
		const row = locals[cdt] && locals[cdt][cdn];
		// A credit note keeps the prices of its invoice
		if (!row || frm.doc.docstatus !== 0 || frm.doc.is_return) return;
		// The sale of a fixed asset
		if (row.asset) return;

		const base = get_base(row);
		if (!base) return;
		if (!row[BASE]) frappe.model.set_value(cdt, cdn, BASE, base);

		const factor = get_factor(row, row[DAYS] || 1);
		const price = base * factor;

		// The base price is stored rounded to the cent, and the factor multiplies that rounding
		if (Math.abs((row.price_list_rate || 0) - price) > 0.01 + 0.005 * factor) {
			frappe.model.set_value(cdt, cdn, "price_list_rate", price).then(() => {
				const discount = row.discount_percentage || 0;
				frappe.model.set_value(cdt, cdn, "rate", price * (1 - discount / 100));
			});
		}
	};

	// Wait for the item details, which contain the price
	const apply_price_later = (frm, cdt, cdn) => {
		clearTimeout(row_timers[cdn]);
		row_timers[cdn] = setTimeout(() => {
			delete row_timers[cdn];
			frappe.after_ajax(() => {
				waiting_for_price.delete(cdn);
				apply_price(frm, cdt, cdn);
			});
		}, 500);
	};

	const form_events = {
		refresh(frm) {
			if (frm.doc.docstatus !== 0) return;
			(frm.doc.items || []).forEach((row) => {
				if (is_copied(row) && !row[BASE]) days_in_price[row.name] = row[DAYS] || 1;
			});
		},

		// Same field name on the document and on its rows
		[DAYS](frm) {
			const days = frm.doc[DAYS];
			if (!(days > 0)) return;

			(frm.doc.items || []).forEach((row) => {
				frappe.model.set_value(row.doctype, row.name, DAYS, days);
			});
			frappe.show_alert({ message: "Jours appliqués à toutes les lignes", indicator: "green" });
		},

		[DISCOUNT](frm) {
			const discount = frm.doc[DISCOUNT];
			if (discount === undefined || discount === null) return;

			(frm.doc.items || []).forEach((row) => {
				if (!is_service(row)) {
					frappe.model.set_value(row.doctype, row.name, "discount_percentage", discount);
				}
			});
			frappe.show_alert({
				message: "Remise appliquée sur le matériel (hors services)",
				indicator: "green",
			});
		},
	};

	const row_events = {
		item_code(frm, cdt, cdn) {
			// The base price and the days of the previous item do not apply to the new price
			const row = locals[cdt][cdn];
			row[BASE] = 0;
			days_in_price[cdn] = 1;
			waiting_for_price.add(cdn);
			apply_price_later(frm, cdt, cdn);
		},

		price_list_rate(frm, cdt, cdn) {
			waiting_for_price.delete(cdn);
			const row = locals[cdt][cdn];
			if (row[BASE] || frm.doc.is_return) return;

			const base = get_base(row);
			if (!base) return;
			frappe.model.set_value(cdt, cdn, BASE, base);
			apply_price_later(frm, cdt, cdn);
		},

		qty: apply_price,
		[DAYS]: apply_price,
	};

	["Quotation", "Sales Order", "Sales Invoice"].forEach((doctype) => {
		frappe.ui.form.on(doctype, form_events);
		frappe.ui.form.on(`${doctype} Item`, row_events);
	});
})();
