// Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

frappe.ui.form.on('Office Posting', {
	refresh: function(frm) {
		frm.set_intro(__("Office members are added and removed by the office's coordinator in the mobile app. It is for daily office attendance only, not event deployments."), "blue");

		// fallback when the office has no coordinator to remove the member from the app
		if (!frm.is_new() && frm.doc.status !== "Ended" && frappe.user.has_role(["System Manager", "DHQ Admin"])) {
			frm.add_custom_button(__("Remove from office"), function() {
				frappe.confirm(
					__("Remove {0} from {1}? Their past attendance and heart points stay.", [frm.doc.desuup_name, frm.doc.branch]),
					function() {
						frappe.call({
							method: "erpnext.training_and_skilling.doctype.office_posting.office_posting.remove_from_office",
							args: { posting: frm.doc.name },
							freeze: true,
							callback: function(r) {
								if (r.message && r.message.last_day) {
									frappe.show_alert({ message: __("Removed. Last day in the office: {0}", [frappe.datetime.str_to_user(r.message.last_day)]), indicator: "green" });
									frm.reload_doc();
								} else {
									frappe.show_alert({ message: __("Removed. Nothing had been marked, so the membership was deleted."), indicator: "green" });
									frappe.set_route("List", "Office Posting");
								}
							}
						});
					}
				);
			});
		}
	}
});
