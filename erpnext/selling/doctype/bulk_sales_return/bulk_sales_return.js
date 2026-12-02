// Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
// For license information, please see license.txt
frappe.ui.form.on('Bulk Sales Return', {
    // onload: function (frm) {
    //     if (frm.doc.is_new){
    //         frm.set_value("sales_return_created", 0);
    //         frm.set_value("sales_return_submitted", 0);
    //         frm.set_value("successful", "");
    //         frm.set_value("failed", "");
    //         frm.set_value("number_of_items", "");
    //         frm.doc.items.forEach(function(row) {
    //             row.return_delivery_note = "";
    //         });
    //         frm.refresh_field("items");
    //     }

    // }, 
    refresh: function (frm) {
        update_item_count(frm);
        if (frm.doc.docstatus == 0) {
			frm.set_intro("");
            if(!frm.is_new() && !frm.doc.sales_return_created) {
				frm.page.clear_actions_menu();
				frm.page.clear_primary_action();
				if(!frm.doc.successful){
					frm.page.add_action_item(__("Get Delivery Note"),
                    function() {
                        frm.events.get_delivery_note(frm);
                    });
                }
                if((frm.doc.items || []).length){
                    frm.page.add_action_item(__('Create Sales Return'), function() {
                        frm.events.create_sales_return(frm);
                    });
                }
                
				if(frm.doc.successful){
                    // Cancel Sales Return
                    frm.page.add_action_item(__('Cancel Sales Return'), function() {
                        frm.save('Cancel').then(()=>{
                            frm.page.clear_actions_menu();
                            frm.page.clear_primary_action();
                            frm.refresh();
                            frm.events.refresh(frm);
                        });
                    });
                }
            }
            else if(frm.doc.sales_return_created){
				frm.page.clear_actions_menu();
				frm.page.clear_primary_action();
				if(!frm.doc.sales_return_submitted){
					// Submit salary slips
					frm.page.add_action_item(__('Submit Sales Return'), function() {
                        frm.save('Submit').then(()=>{
                            frm.page.clear_actions_menu();
                            frm.page.clear_primary_action();
                            frm.refresh();
                            frm.events.refresh(frm);
                        });
                    });
    
                    // Cancel Sales Return
                    frm.page.add_action_item(__('Cancel Sales Return'), function() {
                        frm.save('Cancel').then(()=>{
                            frm.page.clear_actions_menu();
                            frm.page.clear_primary_action();
                            frm.refresh();
                            frm.events.refresh(frm);
                        });
                    });
				}
			}
        } else if(frm.doc.docstatus == 1){
			// cur_frm.page.clear_actions();
			// if(frm.doc.sales_return_submitted || (frm.doc.__onload && frm.doc.__onload.submitted_ss)) {
			// 	frm.events.add_bank_entry_button(frm);
			// }
            const return_delivery_notes = [
                ...new Set(
                    (frm.doc.items || [])
                        .map(row => row.return_delivery_note)
                        .filter(Boolean)
                )
            ];
    
            if (!return_delivery_notes.length) {
                return;
            }
    
            // Accounting Ledger
            frm.add_custom_button(__("Accounting Ledger"), function () {
                frappe.set_route("query-report", "General Ledger", {
                    company: frm.doc.company,
                    from_date: frm.doc.posting_date,
                    to_date: frm.doc.posting_date,
                    voucher_no: return_delivery_notes
                });
            }, __("View"));
    
            // Stock Ledger
            frm.add_custom_button(__("Stock Ledger"), function () {
                frappe.set_route("query-report", "Stock Ledger", {
                    company: frm.doc.company,
                    from_date: frm.doc.posting_date,
                    to_date: frm.doc.posting_date,
                    voucher_no: return_delivery_notes.join(",")
                });
            }, __("View"));
			frm.events.add_bank_entry_button(frm);
		}else{
            frm.page.clear_actions_menu();
		}
    },
    get_delivery_note: function(frm) {
		frm.set_value("number_of_items", 0);
        frm.refresh_field("number_of_items");
        if (frm.doc.branch && frm.doc.warehouse && frm.doc.to_date && frm.doc.from_date <= frm.doc.to_date && frm.doc.customer) {
            frappe.call({
                method: "erpnext.selling.doctype.bulk_sales_return.bulk_sales_return.get_delivery_note",
                args: {
                    branch: frm.doc.branch,
                    warehouse: frm.doc.warehouse,
                    customer: frm.doc.customer,
                    from_date: frm.doc.from_date,
                    to_date: frm.doc.to_date
                },
                callback: function(r) {
                    if (r.message && r.message.length) {
                        // clear existing items
                        frm.clear_table("items");
                        frm.doc.number_of_items = r.message.length;

                        r.message.forEach(function(delivery_note) {
                            let row = frappe.model.add_child(frm.doc, "Bulk Sales Return Items", "items");
                            row.delivery_note = delivery_note.name;
                            row.rate = delivery_note.rate;
                            row.qty = -1 * delivery_note.qty; // negative for return
                            row.is_volumetric = delivery_note.is_volumetric;
                            row.gross_vehicle_weight = delivery_note.gross_vehicle_weight;
                            row.tare_weight = delivery_note.tare_weight;
                            row.volumetric_weight = delivery_note.volumetric_weight;
                            row.uom = delivery_note.uom;
                            row.posting_date = delivery_note.posting_date;
                            row.amount = delivery_note.amount;
                            row.item_code = delivery_note.item_code;
                            row.item_name = delivery_note.item_name;
                            row.warehouse = delivery_note.warehouse;
                            row.against_sales_order = delivery_note.against_sales_order;
                            row.others_equipment = delivery_note.others_equipment;
                            row.vehicle_number = delivery_note.vehicle_number;
                        });

                        frm.refresh_field("items");
                    }
                }
            });
        } else {
            frappe.msgprint(__("Please select Branch, Warehouse, Customer and valid From/To Dates"));
        }
    },

    create_sales_return: function(frm) {
		frm.call({
			doc: frm.doc,
			method: "create_sales_return",
			callback: function(r) {
				frm.refresh();
				frm.toolbar.refresh();
			},
			freeze: true,
			freeze_message: '<span style="color:white; background-color: red; padding: 10px 50px; border-radius: 5px;">Creating Sales Return...</span>'
		})
	},
    
	add_context_buttons: function(frm) {
		if(frm.doc.sales_return_submitted || (frm.doc.__onload && frm.doc.__onload.submitted_ss)) {
			frm.events.add_bank_entry_button(frm);
		} else if(frm.doc.sales_return_created) {
			frm.add_custom_button(__("Submit Salary Slip"), function() {
				submit_salary_slip(frm);
			}).addClass("btn-primary");
		}
	},
});


frappe.ui.form.on("Bulk Sales Return Items", {
	qty: calculate_amount,
    items_add: function(frm) {
        update_item_count(frm);
    },

    items_remove: function(frm) {
        update_item_count(frm);
    },
	is_volumetric: function (frm, cdt, cdn) {
		calculate_qty(frm, cdt, cdn)
	},
	gross_vehicle_weight: function (frm, cdt, cdn) {
		calculate_qty(frm, cdt, cdn)
	},
	tare_weight: function (frm, cdt, cdn) {
		calculate_qty(frm, cdt, cdn)
	},
	volumetric_weight: function (frm, cdt, cdn) {
		calculate_qty(frm, cdt, cdn)
	},
});

var calculate_qty = function (frm, cdt, cdn) {
	let item = locals[cdt][cdn]
	if (cint(item.is_volumetric) == 1) {
		item.qty = item.volumetric_weight
		item.gross_vehicle_weight = item.tare_weight = 0
	} else {
		if (flt(item.gross_vehicle_weight) > 0 && flt(item.tare_weight) > 0) {
			item.qty = flt(item.gross_vehicle_weight) - flt(item.tare_weight)
			item.volumetric_weight = 0
		}
	}
	item.qty = item.qty * -1
	frm.trigger("qty", cdt, cdn)
	frm.refresh_fields("items")
}

function calculate_amount(frm, cdt, cdn) {
	let row = locals[cdt][cdn];

	if (row.qty) {
		frappe.model.set_value(cdt, cdn, "amount", row.qty * row.rate);
	}
}


function update_item_count(frm) {
    let count = frm.doc.items ? frm.doc.items.length : 0;
    frm.set_value("number_of_items", count);
    frm.refresh_field("number_of_items");

}