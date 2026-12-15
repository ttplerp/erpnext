// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

// Attendance the Gojays mark in the app for event deployments only (not Trainee, OJT, Production or Office).
frappe.query_reports["Deployment Attendance"] = {
	"filters": [
		{
			"fieldname": "from_date",
			"label": __("From Date"),
			"fieldtype": "Date",
			"default": frappe.datetime.month_start(),
			"reqd": 1
		},
		{
			"fieldname": "to_date",
			"label": __("To Date"),
			"fieldtype": "Date",
			"default": frappe.datetime.get_today(),
			"reqd": 1
		},
		{
			"fieldname": "group_by",
			"label": __("Group By"),
			"fieldtype": "Select",
			"options": ["Desuup", "Date"],
			"default": "Desuup"
		},
		{
			"fieldname": "deployment",
			"label": __("Deployment"),
			"fieldtype": "Link",
			"options": "Desuup Deployment",
			"get_query": () => ({ filters: { docstatus: 1 } }),
			"on_change": () => {
				// show the whole deployment, up to today
				const deployment = frappe.query_report.get_filter_value("deployment");
				if (!deployment) {
					frappe.query_report.refresh();
					return;
				}
				frappe.db.get_value("Desuup Deployment", deployment, ["start_date", "end_date"]).then(({ message }) => {
					const today = frappe.datetime.get_today();
					let end = message.end_date < today ? message.end_date : today;
					if (end < message.start_date) end = message.start_date; // not started yet
					frappe.query_report.set_filter_value({ from_date: message.start_date, to_date: end });
				});
			}
		},
		{
			"fieldname": "desuup",
			"label": __("Desuup"),
			"fieldtype": "Link",
			"options": "Desuup"
		}
	]
};
