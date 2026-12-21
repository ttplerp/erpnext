// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

// Desuups who have chosen a Pelsung Cohort (from the mobile app or the Desuup form).
frappe.query_reports["Pelsung Cohort Report"] = {
	"filters": [
		{
			"fieldname": "pelsung_cohort",
			"label": __("Pelsung Cohort"),
			"fieldtype": "Link",
			"options": "Pelsung Cohort"
		},
		{
			"fieldname": "dzongkhag",
			"label": __("Dzongkhag"),
			"fieldtype": "Link",
			"options": "Dzongkhags"
		},
		{
			"fieldname": "batch_number",
			"label": __("Desuung Batch"),
			"fieldtype": "Link",
			"options": "Desuung Batch"
		},
		{
			"fieldname": "gender",
			"label": __("Gender"),
			"fieldtype": "Select",
			"options": "\nMale\nFemale"
		}
	]
};
