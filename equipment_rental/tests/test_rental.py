import json
import shutil
import subprocess
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from equipment_rental import install, rental, settings

APP = Path(__file__).parent.parent
SCRIPT = APP / "public" / "js" / "rental.js"
NODE = shutil.which("node")
HALF_DAYS = [n / 2 for n in range(1, 801)]

# Every whole day of the default table
WHOLE_DAYS = {
	**{1: 1, 2: 1.5, 3: 2, 4: 2.5, 5: 3, 6: 3.25, 7: 3.5, 8: 3.75, 9: 4, 10: 4.25, 11: 4.5, 12: 4.75},
	**{13: 5, 14: 5.25, 15: 5.5, 16: 5.75, 17: 5.95, 18: 6.15, 19: 6.35, 20: 6.5, 21: 6.65, 22: 6.8},
	**{23: 6.95, 24: 7.1, 25: 7.25, 26: 7.4, 27: 7.55, 28: 7.7, 29: 7.85, 30: 8},
	**{day: round(day * 8 / 30, 4) for day in range(31, 361)},
}

DEFAULTS = {
	"points": [list(point) for point in settings.DEFAULT_POINTS],
	"extra_day": settings.DEFAULT_EXTRA_DAY,
	"service_groups": list(settings.DEFAULT_SERVICE_GROUPS),
}


def setUpModule():
	patcher = patch.object(settings, "load", return_value={})
	patcher.start()
	unittest.addModuleCleanup(patcher.stop)


# A small imitation of the form, enough to run the handlers of rental.js
FORM = """
const handlers = {};
let timers = [];
global.locals = {};
global.setTimeout = (fn) => timers.push(fn);
global.clearTimeout = (id) => { if (id) timers[id - 1] = null; };
const run_timers = () => { while (timers.some(Boolean)) { const t = timers; timers = []; t.forEach((f) => f && f()); } };
const trigger = (dt, field, ...args) => ((handlers[dt] || {})[field] || []).forEach((fn) => fn(...args));
let frm;
global.frappe = {
	boot: BOOT,
	provide: () => { global.equipment_rental = global.equipment_rental || {}; equipment_rental.rental = equipment_rental.rental || {}; },
	show_alert: () => {},
	after_ajax: (fn) => fn(),
	ui: { form: { on: (dt, events) => {
		handlers[dt] = handlers[dt] || {};
		for (const key in events) (handlers[dt][key] = handlers[dt][key] || []).push(events[key]);
	} } },
	model: { set_value: (cdt, cdn, field, value) => {
		const row = locals[cdt][cdn];
		if (row[field] !== value) { row[field] = value; trigger(cdt, field, frm, cdt, cdn); }
		return { then: (fn) => fn() };
	} },
};
const open_form = (doctype, rows, values = {}) => {
	const cdt = doctype + " Item";
	rows.forEach((row, i) => Object.assign(row, { doctype: cdt, name: "row" + i }));
	locals[cdt] = Object.fromEntries(rows.map((row) => [row.name, row]));
	frm = { doc: { docstatus: 0, items: rows, ...values }, fields_dict: {} };
	frm.set_value = (field, value) => {
		if (!(field in frm.fields_dict)) throw new Error("no field " + field);
		frm.doc[field] = value;
	};
	trigger(doctype, "refresh", frm);
	return frm;
};
const change = (row, field, value) => { frappe.model.set_value(row.doctype, row.name, field, value); run_timers(); };
const load = () => new Function(require("fs").readFileSync(process.argv[1], "utf8"))();
load();
"""


def run_js(code, pricing=None):
	"""Run `code` after loading rental.js in the imitated form. Return what it passes to `out`."""
	boot = json.dumps({"equipment_rental": pricing or DEFAULTS})
	program = FORM.replace("BOOT", boot) + "const out = (v) => console.log(JSON.stringify(v));\n" + code
	result = subprocess.run(
		[NODE, "-e", program, str(SCRIPT)], capture_output=True, text=True, encoding="utf-8", check=False
	)
	if result.returncode:
		raise AssertionError(result.stderr)
	return json.loads(result.stdout)


class Row(SimpleNamespace):
	def get(self, key, default=None):
		return getattr(self, key, default)

	def precision(self, field):
		return 2


def make_row(price, days=3, base=100, **kwargs):
	values = {
		"name": "row1",
		"idx": 1,
		"item_name": "Console",
		"item_group": "Son",
		"rental_base_rate": base,
		"rental_days": days,
		"price_list_rate": price,
		"discount_percentage": 0,
		"pricing_rules": "",
	}
	row = Row(**{**values, **kwargs})
	if "rate" not in kwargs:
		row.rate = None if price is None else price * (1 - row.discount_percentage / 100)
	return row


class TestCoefficient(unittest.TestCase):
	def test_whole_days_are_unchanged(self):
		self.assertEqual({day: rental.get_coefficient(day) for day in range(1, 361)}, WHOLE_DAYS)
		self.assertEqual([rental.get_coefficient(day) for day in (30, 60, 90, 360)], [8, 16, 24, 96])
		self.assertEqual(rental.get_coefficient(370), 98.67)

	def test_half_days_after_the_first_are_free(self):
		for days, coefficient in {
			0.5: 0.5,
			1.5: 1,
			2.5: 1.5,
			3.5: 2,
			60.5: 16,
			360.5: 96,
		}.items():
			self.assertEqual(rental.get_coefficient(days), coefficient)

	def test_never_decreases(self):
		values = [rental.get_coefficient(days) for days in HALF_DAYS]
		self.assertEqual(values, sorted(values))

	def test_same_defaults_without_settings(self):
		self.assertEqual(settings.get_pricing(), DEFAULTS)

	def test_table_of_the_settings(self):
		doc = {
			"coefficients": [Row(days=10, coefficient=4), Row(days=2, coefficient=2)],
			"extra_day": 0,
			"service_groups": [Row(item_group="Crew")],
		}
		with patch.object(settings, "load", return_value=doc):
			pricing = settings.get_pricing()
			self.assertEqual(pricing["points"], [[2, 2], [10, 4]])
			values = {1: 1, 2: 2, 6: 3, 10: 4, 50: 4}
			self.assertEqual({days: rental.get_coefficient(days) for days in values}, values)
			crew = {"rental_days": 6, "item_group": "Crew"}
			self.assertEqual(rental.get_factor(crew), 6)
		if NODE:
			result = run_js(f"out({list(values)}.map(equipment_rental.rental.get_coefficient));", pricing)
			self.assertEqual(result, list(values.values()))

	@unittest.skipUnless(NODE, "node is not installed")
	def test_same_result_in_javascript(self):
		result = run_js(f"out({HALF_DAYS}.map(equipment_rental.rental.get_coefficient));")
		self.assertEqual(result, [rental.get_coefficient(days) for days in HALF_DAYS])


@unittest.skipUnless(NODE, "node is not installed")
class TestForm(unittest.TestCase):
	def test_price_follows_days_and_keeps_discount(self):
		for doctype in ("Quotation", "Sales Order", "Sales Invoice"):
			row = run_js(
				f"const row = {{ price_list_rate: 100, discount_percentage: 10 }}; open_form('{doctype}', [row]);"
				"change(row, 'rental_days', 2.5); change(row, 'rental_days', 3); out(row);"
			)
			self.assertEqual((row["rental_base_rate"], row["price_list_rate"], row["rate"]), (100, 200, 180))

	def test_days_of_the_document_go_to_every_line(self):
		for doctype in ("Quotation", "Sales Invoice"):
			for days, prices in ((3, [200, 150]), (0, [100, 50])):
				doc = run_js(
					f"""
					const rows = [{{ price_list_rate: 100 }}, {{ price_list_rate: 50, item_group: "Services" }}];
					const form = open_form("{doctype}", rows, {{ rental_days: {days} }});
					trigger("{doctype}", "rental_days", form); run_timers();
					out(form.doc);
					"""
				)
				self.assertEqual([row["price_list_rate"] for row in doc["items"]], prices)

	def test_equipment_discount_leaves_services(self):
		doc = run_js(
			"""
			const rows = [{ price_list_rate: 100 }, { price_list_rate: 50, item_group: "Services" }];
			const form = open_form("Quotation", rows, { rental_discount: 20 });
			trigger("Quotation", "rental_discount", form); run_timers();
			out(form.doc);
			"""
		)
		self.assertEqual([row.get("discount_percentage") for row in doc["items"]], [20, None])

	def test_loading_the_file_again_adds_no_handler(self):
		self.assertEqual(run_js("load(); load(); out(handlers['Quotation Item'].qty.length);"), 1)

	def test_copied_row_without_base_is_not_multiplied_twice(self):
		row = run_js(
			"""
			const row = { price_list_rate: 200, rental_days: 3, so_detail: "x" };
			open_form("Sales Invoice", [row]);
			change(row, "qty", 2);
			const after_qty = row.price_list_rate;
			change(row, "rental_days", 5);
			out({ ...row, after_qty });
			"""
		)
		self.assertEqual((row["after_qty"], row["rental_base_rate"], row["price_list_rate"]), (200, 100, 300))

	def test_new_item_replaces_the_base_price(self):
		row = run_js(
			"""
			const row = { item_code: "A", price_list_rate: 200, rental_base_rate: 100, rental_days: 3 };
			open_form("Quotation", [row]);
			frappe.model.set_value(row.doctype, row.name, "item_code", "B");
			// The answer of the server can change the quantity before the price
			frappe.model.set_value(row.doctype, row.name, "qty", 1);
			frappe.model.set_value(row.doctype, row.name, "price_list_rate", 40);
			run_timers();
			out(row);
			"""
		)
		self.assertEqual((row["rental_base_rate"], row["price_list_rate"]), (40, 80))

	def test_credit_note_keeps_its_price(self):
		row = run_js(
			"const row = { price_list_rate: 150, rental_base_rate: 100, rental_days: 3 };"
			"open_form('Sales Invoice', [row], { is_return: 1 }); change(row, 'qty', -1); out(row);"
		)
		self.assertEqual(row["price_list_rate"], 150)


class TestServerCheck(unittest.TestCase):
	def check(self, row, previous=None, **values):
		"""Run the hook. Return the price, the rate and the colours of the messages."""
		previous_doc = Row(items=[previous]) if previous else None
		doc = Row(**{"docstatus": 0, "items": [row], **values}, get_doc_before_save=lambda: previous_doc)
		with (
			patch.object(rental, "frappe") as frappe,
			patch.object(rental, "fmt_money", side_effect=lambda value, currency=None: f"{value:.2f}"),
		):
			rental.check_rental_prices(doc)
		self.message = " ".join(call.args[0] for call in frappe.msgprint.call_args_list)
		colours = [call.kwargs["indicator"] for call in frappe.msgprint.call_args_list]
		return row.price_list_rate, row.rate, colours

	def assert_untouched(self, row, previous=None, colours=(), **values):
		before = (row.price_list_rate, row.rate)
		self.assertEqual(self.check(row, previous, **values), (*before, list(colours)))

	def test_correct_price(self):
		self.assert_untouched(make_row(200))
		self.assert_untouched(make_row(300, item_group="Services"))
		self.assert_untouched(make_row(150, days=2.5))

	def test_new_row_with_the_price_of_one_day(self):
		self.assertEqual(self.check(make_row(500, base=500, item_group="Services")), (1500, 1500, ["blue"]))
		self.assertEqual(self.check(make_row(100, discount_percentage=10)), (200, 180, ["blue"]))

	def test_days_changed_without_the_price(self):
		self.assertEqual(self.check(make_row(200, days=5), make_row(200, days=3)), (300, 300, ["blue"]))

	def test_item_changed_without_the_coefficient(self):
		self.assertEqual(self.check(make_row(40, base=40), make_row(200)), (80, 80, ["blue"]))

	def test_manual_price_is_kept(self):
		orange = ["orange"]
		self.assert_untouched(make_row(1400, days=4, base=400, item_group="Services"), colours=orange)
		# One day charged on purpose: accepted on the second save, and after a change of days
		self.assert_untouched(make_row(100), make_row(200), orange)
		self.assert_untouched(make_row(100), make_row(100), orange)
		self.assert_untouched(make_row(150, days=5), make_row(150, days=3), orange)

	def test_final_rate_typed_by_the_user_is_kept(self):
		self.assert_untouched(make_row(100, rate=80), colours=["orange"])
		self.assert_untouched(make_row(100, rate=120, margin_rate_or_amount=20), colours=["orange"])

	def test_copied_rows_are_kept(self):
		for field in rental.SOURCE_ROW_FIELDS:
			self.assert_untouched(make_row(100, **{field: "x"}), colours=["orange"])
		self.assert_untouched(make_row(100), amended_from="D-1", colours=["orange"])

	def test_row_without_a_price_gets_the_rental_price(self):
		# Import or API. ERPNext would fill in the price of one day.
		self.assertEqual(self.check(make_row(None)), (200, 200, []))
		self.assertEqual(self.check(make_row(None, discount_percentage=10)), (200, 180, []))
		self.assertEqual(self.check(make_row(None, item_group="Services")), (300, 300, []))
		self.assert_untouched(make_row(None, rate=80))

	def test_missing_item_group_is_read_from_the_item(self):
		row = make_row(None, item_group=None, item_code="TECH")
		with patch.object(rental, "is_price_for", return_value=True):
			with patch.object(rental, "frappe") as frappe:
				frappe.get_cached_value.return_value = "Services"
				rental.check_rental_prices(Row(docstatus=0, items=[row], get_doc_before_save=lambda: None))
		self.assertEqual(row.item_group, "Services")

	def test_ignored_documents(self):
		for values in ({"docstatus": 1}, {"docstatus": 2}, {"is_return": 1}, {"is_consolidated": 1}):
			self.assert_untouched(make_row(100), **values)

	def test_ignored_rows(self):
		self.assert_untouched(make_row(100, base=0))
		self.assert_untouched(make_row(100, base=None))
		self.assert_untouched(make_row(100, days=0))
		self.assert_untouched(make_row(100, pricing_rules='["PR-1"]'))
		self.assert_untouched(make_row(100, is_free_item=1))
		self.assert_untouched(make_row(100, pos_invoice="POS-1"))

	def test_less_than_one_day_is_possible_with_a_message(self):
		self.assert_untouched(make_row(50, days=0.5), colours=["orange"])
		self.assertIn("0,5 jour", self.message)
		self.assert_untouched(make_row(50, days=0.5, item_group="Services"), colours=["orange"])
		self.assert_untouched(make_row(100, days=1))

	def test_rounded_base_price_gives_no_message(self):
		# 1000 for 30 days is 125 a day; 100 for 6 days is 30.769..., stored as 30.77
		self.assert_untouched(make_row(100, days=6, base=30.77))

	def test_one_message_with_escaped_names(self):
		rows = [make_row(150, item_name="<b>A</b>"), make_row(160, name="row2", idx=2)]
		self.assertEqual(self.check(rows[0], items=rows)[2], ["orange"])
		self.assertIn("Ligne", self.message)
		self.assertNotIn("<b>A", self.message)


class TestFixtures(unittest.TestCase):
	def load(self, name):
		return {row["name"]: row for row in json.loads((APP / "fixtures" / name).read_text(encoding="utf-8"))}

	def test_base_price_is_copied_from_quotation_to_invoice(self):
		fields = self.load("custom_field.json")
		for doctype in ("Quotation Item", "Sales Order Item", "Sales Invoice Item"):
			field = fields[f"{doctype}-rental_base_rate"]
			self.assertEqual((field["dt"], field["fieldtype"], field["no_copy"]), (doctype, "Currency", 0))

	def test_few_fields_with_clean_names(self):
		fields = self.load("custom_field.json")
		self.assertEqual(len(fields), 10)
		for field in fields.values():
			self.assertTrue(field["fieldname"].startswith("rental_"))


class TestSummary(unittest.TestCase):
	def test_one_line_per_number_of_days_without_services(self):
		rows = [make_row(1, days=days) for days in (3, 1, 2.5, 3)] + [
			make_row(1, days=4, item_group="Services")
		]
		self.assertEqual(
			rental.get_coefficient_summary(Row(items=rows)),
			[
				"Coef appliqué pour 2,5 jours de location : 1,5",
				"Coef appliqué pour 3 jours de location : 2",
			],
		)


class TestInstall(unittest.TestCase):
	def test_settings_are_filled_with_existing_groups_only(self):
		doc = MagicMock(get=lambda field: [])
		with patch.object(install, "frappe") as frappe:
			frappe.db.exists.side_effect = lambda doctype, name: name == "Services"
			frappe.get_doc.return_value = doc
			install.after_install()
		rows = [(call.args[0], call.args[1]) for call in doc.append.call_args_list]
		self.assertEqual(len([row for row in rows if row[0] == "coefficients"]), len(settings.DEFAULT_POINTS))
		self.assertEqual(
			[row for row in rows if "groups" in row[0]], [("service_groups", {"item_group": "Services"})]
		)
		self.assertEqual(frappe.get_doc.call_args_list[0].args[0]["price_list_name"], "Standard Renting")
		doc.save.assert_called_once()

	def test_existing_settings_are_kept(self):
		doc = MagicMock(get=lambda field: ["row"])
		with patch.object(install, "frappe") as frappe:
			frappe.get_doc.return_value = doc
			install.after_install()
		doc.save.assert_not_called()
