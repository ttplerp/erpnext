// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.listview_settings["Office Coordinator Assignment"] = {
	onload(listview) {
		// A Dzongkhag Coordinator has no permission on Dzongkhags, Branch or Desuup, so the standard
		// filters search through the office attendance queries (only their own dzongkhags' offices)
		// and skip Frappe's link check, which needs Read or Select on those doctypes.
		const method = "erpnext.training_and_skilling.office_attendance.";
		const fields = listview.page.fields_dict;
		const queries = {
			dzongkhag: () => ({ query: method + "dzongkhag_query" }),
			branch: () => ({
				query: method + "office_query",
				filters: { dzongkhag: fields.dzongkhag && fields.dzongkhag.get_value() }
			}),
			desuup: () => ({
				query: method + "office_desuup_query",
				filters: {
					dzongkhag: fields.dzongkhag && fields.dzongkhag.get_value(),
					branch: fields.branch && fields.branch.get_value()
				}
			})
		};
		for (const [fieldname, get_query] of Object.entries(queries)) {
			if (!fields[fieldname]) continue;
			fields[fieldname].df.ignore_link_validation = 1;
			fields[fieldname].get_query = get_query;
		}
	}
};
