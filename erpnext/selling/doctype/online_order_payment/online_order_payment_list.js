// Added by Gagen
frappe.listview_settings['Online Order Payment'] = {
	add_fields: ["status"],
	get_indicator: function(doc) {
		const colors = {
			"Payment verified": "grey",
			"Ready for pickup": "blue",
			"Delivered": "green",
		};
		if (doc.docstatus == 1 && colors[doc.status]) {
			return [__(doc.status), colors[doc.status], "status,=," + doc.status];
		}
	}
};
