// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt

// Added by Gagen
const ONLINE_ORDER_STEPS = ["Ordered", "Payment verified", "Ready for pickup", "Delivered"];

frappe.ui.form.on('Online Order Payment', {
	// Added by Gagen
	setup: function(frm) {
		frm.set_query("online_order", function() {
			return { filters: { docstatus: 1, status: "Ordered" } };
		});
	},
	// Added by Gagen
	onload: function(frm) {
		if (frm.is_new() && !frm.doc.business_activity) {
			frappe.db.get_single_value("Online Shopping Settings", "default_business_activity").then((value) => {
				frm.set_value("business_activity", value || "Sale of goods");
			});
		}
	},
	refresh: function(frm) {
		// Added by Gagen
		show_order_steps(frm);
		if (frm.doc.docstatus == 1 && frm.doc.status === "Payment verified") {
			add_step_button(frm, __("Ready for Pickup"),
				"erpnext.selling.doctype.online_order.online_order.mark_ready_for_pickup",
				__("Mark order {0} as ready for pickup and notify the Desuup?", [frm.doc.online_order]));
		}
		if (frm.doc.docstatus == 1 && frm.doc.status === "Ready for pickup") {
			add_step_button(frm, __("Deliver"),
				"erpnext.selling.doctype.online_order.online_order.create_stock_entry",
				__("Deliver order {0}? This creates the stock issue and notifies the Desuup.", [frm.doc.online_order]));
		}

		if(frm.doc.docstatus == 1){
			frm.add_custom_button(
				__("Accounting Ledger"),
				function () {
					frappe.route_options = {
						voucher_no: frm.doc.name,
						from_date: frm.doc.posting_date,
						to_date: frm.doc.posting_date,
						group_by_voucher: false,
						include_dimensions: 0,
					};
					frappe.set_route("query-report", "General Ledger");
				},
				__("View")
			);
			}
	}
});

// Added by Gagen
function add_step_button(frm, label, method, confirm_msg) {
	frm.add_custom_button(label, function() {
		frappe.confirm(confirm_msg, function() {
			frappe.call({
				method: method,
				args: { docname: frm.doc.online_order },
				freeze: true,
				callback: function() { frm.reload_doc(); }
			});
		});
	}).addClass("btn-primary");
}

// Added by Gagen
function show_order_steps(frm) {
	if (frm.doc.docstatus == 2) return;
	const current = frm.doc.docstatus == 0 ? 0 : ONLINE_ORDER_STEPS.indexOf(frm.doc.status);
	const steps = ONLINE_ORDER_STEPS.map((step, i) => {
		const label = frappe.utils.escape_html(__(step));
		if (i < current) return `<span class="text-muted">&#10003; ${label}</span>`;
		if (i === current) return `<b>${label}</b>`;
		return `<span class="text-muted">${label}</span>`;
	});
	frm.dashboard.set_headline(steps.join(" &rarr; "));
}
