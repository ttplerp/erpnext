frappe.listview_settings['Office Posting'] = {
	add_fields: ["status"],
	get_indicator: function(doc) {
		const colors = { "Active": "green", "Upcoming": "blue", "Ended": "grey" };
		if (doc.status) {
			return [__(doc.status), colors[doc.status] || "grey", "status,=," + doc.status];
		}
	}
};
