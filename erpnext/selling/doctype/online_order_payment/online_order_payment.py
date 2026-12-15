# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import flt
from erpnext.controllers.accounts_controller import AccountsController
# Added by Gagen
from erpnext.custom_utils import create_message
from erpnext.selling.doctype.online_order.online_order import get_order_for_step, get_default_business_activity

class OnlineOrderPayment(AccountsController):
    def validate(self):
        # Added by Gagen
        if not self.business_activity:
            self.business_activity = get_default_business_activity()

        self.validate_data()
        # Added by Gagen
        get_order_for_step(self.online_order, "Payment verified")

    def validate_data(self):
        total_amount = 0
        for a in self.items:
            a.total_price = flt(a.qty) * flt(a.price)
            total_amount += flt(a.total_price)
        self.total_amount = total_amount

    # Added by Gagen
    def before_submit(self):
        self.status = "Payment verified"

    def on_submit(self):
        #self.create_stock_entry()
        self.make_gl_entry()
        self.update_order()

    # Added by Gagen
    def before_cancel(self):
        super().before_cancel()
        order_status = frappe.db.get_value("Online Order", self.online_order, "status", for_update=True)
        if order_status != "Payment verified":
            frappe.throw("Cannot cancel: Online Order {0} is already <b>{1}</b>.".format(self.online_order, order_status),
                title="Step Not Allowed")

    # Added by Gagen
    def on_cancel(self):
        self.ignore_linked_doctypes = ("GL Entry", "Payment Ledger Entry")
        super().on_cancel()
        from erpnext.accounts.general_ledger import make_reverse_gl_entries
        make_reverse_gl_entries(voucher_type=self.doctype, voucher_no=self.name)
        o = frappe.get_doc("Online Order", self.online_order)
        o.db_set("status", "Ordered", update_modified=False)
        self.db_set("status", "Cancelled")
        create_message(o, o.desuup, "Payment for your order {0} was cancelled. Please contact the store.".format(o.name))

    def create_stock_entry(self):
        s = frappe.new_doc("Stock Entry")
        s.title = "online ordered by {}".format(self.desuup_name)
        s.branch = self.branch
        s.stock_entry_type = "Material Issue"
        s.posting_date = self.posting_date
        s.from_warehouse = self.warehouse

        for i in self.items:
            s.append("items", {
                "item_code": i.item_code,
                "s_warehouse": self.warehouse,
                "qty": i.qty,
                "cost_enter": self.cost_center
            })
        s.docstatus = 1
        s.save(ignore_permissions=True)
        self.db_set("stock_entry", s.name)

    def update_order(self):
        o = frappe.get_doc("Online Order", self.online_order)
        o.db_set("status", "Payment verified", update_modified=False)
        # Added by Gagen
        create_message(o, o.desuup, "Your payment for order {0} has been verified.".format(o.name))

    def make_gl_entry(self):
        from erpnext.accounts.general_ledger import make_gl_entries
        gl_entries = []

        income_account = frappe.db.get_value("Company", self.company, "online_sales_income")
        bank_account = frappe.db.get_value("Company", self.company, "online_bank_account")
        if not income_account:
            frappe.throw("Setup Online Sales Income Account in Accounts Settings")
        if not bank_account:
            frappe.throw("Setup Online Sales Bank Account in Accounts Settings")

        gl_entries.append(
            self.get_gl_dict({
                "account": bank_account,
                "debit": self.total_amount,
                "debit_in_account_currency": self.total_amount,
                "voucher_no": self.name,
                "voucher_type": self.doctype,
                "cost_center": self.cost_center,
                "business_activity": self.business_activity
            }, self.currency)
        )

        gl_entries.append(
            self.get_gl_dict({
                "account": income_account,
                "credit": self.total_amount,
                "credit_in_account_currency": self.total_amount,
                "voucher_no": self.name,
                "voucher_type": self.doctype,
                "business_activity": self.business_activity,
                "cost_center": self.cost_center
                }, self.currency)
            )
        make_gl_entries(gl_entries, cancel=(self.docstatus == 2),update_outstanding="Yes", merge_entries=False)

