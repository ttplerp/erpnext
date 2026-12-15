// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('Office Coordinator Assignment', {
	refresh: function(frm) {
		frm.set_intro(__("The coordinator keeps this office's member list and takes daily attendance in the mobile app (office staff only, not event deployments). Their own attendance is marked Present when they submit. Saving a new assignment ends the office's previous coordinator."), "blue");
	},
	to_date: function(frm) {
		if (frm.doc.to_date && frm.doc.from_date && frm.doc.to_date < frm.doc.from_date) {
			frappe.msgprint(__("To Date cannot be before From Date"));
			frm.set_value("to_date", null);
		}
	}
});
