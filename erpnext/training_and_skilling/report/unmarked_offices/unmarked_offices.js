// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

// A Dzongkhag Coordinator is offered, and shown, only the offices of their own dzongkhags; the
// server applies the same limit whatever the filters say. The Link filters search through the
// office attendance queries and skip Frappe's link check, which needs Read or Select permission on
// Branch, Dzongkhags or Desuup that the Dzongkhag Coordinator role does not have.
frappe.query_reports["Unmarked Offices"] = {
	"filters": [
		{
			"fieldname": "date",
			"label": __("Date"),
			"fieldtype": "Date",
			"default": frappe.datetime.get_today(),
			"reqd": 1
		},
		{
			"fieldname": "dzongkhag",
			"label": __("Dzongkhag"),
			"fieldtype": "Link",
			"options": "Dzongkhags",
			"ignore_link_validation": 1,
			"get_query": () => ({ query: "erpnext.training_and_skilling.office_attendance.dzongkhag_query" }),
			"on_change": () => {
				// an office picked earlier may not be in the new dzongkhag
				if (frappe.query_report.get_filter_value("branch")) {
					frappe.query_report.set_filter_value("branch", "");
				} else {
					frappe.query_report.refresh();
				}
			}
		},
		{
			"fieldname": "branch",
			"label": __("Office (Branch)"),
			"fieldtype": "Link",
			"options": "Branch",
			"ignore_link_validation": 1,
			"get_query": () => ({
				query: "erpnext.training_and_skilling.office_attendance.office_query",
				filters: { dzongkhag: frappe.query_report.get_filter_value("dzongkhag") }
			})
		},
		{
			"fieldname": "only_unmarked",
			"label": __("Only offices with unmarked Desuups"),
			"fieldtype": "Check",
			"default": 1
		}
	]
};
