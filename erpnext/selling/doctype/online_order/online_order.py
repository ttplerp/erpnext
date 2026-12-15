# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import cint, flt, today
from frappe.model.mapper import get_mapped_doc
from erpnext.custom_utils import create_message

# Added by Gagen
ORDER_STEPS = ["Ordered", "Payment verified", "Ready for pickup", "Delivered"]

class OnlineOrder(Document):
    def validate(self):
        self.validate_items()

    def validate_items(self):
        total_price = 0
        for a in self.items:
            if a.qty < 1:
                frappe.throw(f"Invalid quantity for {a.item_code}")
            a.price = frappe.db.get_value("Online Shopping Settings Item", {"item_code": a.item_code, "disable": 0}, "selling_price")
            if not a.price:
                frappe.throw(f"Invalid item {a.item_code}")
            if not flt(a.price) > 0:
                frappe.throw(f"Invalid price for {a.item_name}")
            # Added by Gagen
            a.size = get_item_variant_details(a.item_code).get("size")
            a.total_price = cint(a.qty) * flt(a.price)
            total_price += flt(a.total_price)
        self.total_amount = total_price

    # Added by Gagen
    def before_submit(self):
        self.status = "Ordered"
        self.ready_for_pickup = 0

    def on_submit(self):
        self.validate_status()

    def on_update_after_submit(self):
        self.validate_status()

    def validate_status(self):
        if self.ready_for_pickup:
            # Added by Gagen
            if self.status in ("Ready for pickup", "Delivered"):
                return
            get_order_for_step(self.name, "Ready for pickup")
            validate_pickup_stock(self)
            set_payment_status(self.name, "Ready for pickup")

            self.db_set("status", "Ready for pickup")
            create_message(self, self.desuup, "Your order is ready for pickup")

    # Added by Gagen
    def before_cancel(self):
        create_message(self, self.desuup, "Your order {0} has been cancelled. Please contact the store for details.".format(self.name))

    # Added by Gagen
    def on_cancel(self):
        self.ignore_linked_doctypes = ("Message",)

# Added by Gagen
def get_order_for_step(order_name, next_status):
    order = frappe.db.get_value("Online Order", order_name, ["docstatus", "status"], as_dict=True, for_update=True)
    if not order or order.docstatus != 1:
        frappe.throw("Online Order {0} must be submitted first".format(order_name))

    required_status = ORDER_STEPS[ORDER_STEPS.index(next_status) - 1]
    if order.status != required_status:
        frappe.throw("Online Order {0} is <b>{1}</b>. It must be <b>{2}</b> before it can be marked <b>{3}</b>.".format(
            order_name, order.status, required_status, next_status), title="Step Not Allowed")

    if next_status != "Payment verified" and not frappe.db.exists("Online Order Payment", {"online_order": order_name, "docstatus": 1}):
        frappe.throw("Online Order {0} has no submitted Online Order Payment. Verify the payment first.".format(order_name),
            title="Step Not Allowed")

# Added by Gagen
def validate_pickup_stock(order):
    needed = {}
    for i in order.items:
        needed[i.item_code] = needed.get(i.item_code, 0) + flt(i.qty)

    for item_code, qty in needed.items():
        actual_qty = flt(frappe.db.get_value("Bin", {"item_code": item_code, "warehouse": order.warehouse}, "actual_qty"))
        reserved_qty = flt(frappe.db.sql("""select sum(i.qty) from `tabOnline Order Item` i
            inner join `tabOnline Order` o on o.name = i.parent
            where o.docstatus = 1 and o.status = 'Ready for pickup' and o.warehouse = %s
            and i.item_code = %s and o.name != %s""", (order.warehouse, item_code, order.name))[0][0])
        available_qty = actual_qty - reserved_qty
        if available_qty < qty:
            frappe.throw("Not enough stock of <b>{0}</b> in <b>{1}</b>: {2:g} available ({3:g} in stock, {4:g} kept for other orders ready for pickup), {5:g} needed.".format(
                item_code, order.warehouse, max(available_qty, 0), actual_qty, reserved_qty, qty), title="Insufficient Stock")

# Added by Gagen
def set_payment_status(order_name, status):
    frappe.db.set_value("Online Order Payment", {"online_order": order_name, "docstatus": 1}, "status", status)

# Added by Gagen
@frappe.whitelist()
def mark_ready_for_pickup(docname):
    order = frappe.get_doc("Online Order", docname)
    order.ready_for_pickup = 1
    order.save()

# Added by Gagen
def get_item_variant_details(item_code):
    variant_of = frappe.db.get_value("Item", item_code, "variant_of")
    size = None
    if variant_of:
        size = frappe.db.get_value("Item Variant Attribute",
            {"parent": item_code, "parenttype": "Item", "attribute": "Size"}, "attribute_value")
    return {"variant_of": variant_of, "size": size}

# Added by Gagen
def get_default_business_activity():
    return frappe.db.get_single_value("Online Shopping Settings", "default_business_activity") or "Sale of goods"

@frappe.whitelist()
def create_stock_entry(docname):
    # Added by Gagen
    frappe.has_permission("Online Order", "write", docname, throw=True)
    get_order_for_step(docname, "Delivered")

    o = frappe.get_doc("Online Order", docname)
    s = frappe.new_doc("Stock Entry")
    s.title = "online ordered by {}".format(o.desuup_name)
    s.branch = o.branch
    s.stock_entry_type = "Material Issue"
    s.posting_date = today()
    s.from_warehouse = o.warehouse

    for i in o.items:
        s.append("items", {
            "item_code": i.item_code,
            "s_warehouse": o.warehouse,
            "qty": i.qty,
            "cost_enter": o.cost_center
        })
    s.docstatus = 1
    s.save(ignore_permissions=True)
    o.db_set("stock_entry", s.name)
    o.db_set("status", "Delivered")
    # Added by Gagen
    set_payment_status(o.name, "Delivered")
    create_message(o, o.desuup, "Your order {0} has been delivered. Thank you.".format(o.name))

@frappe.whitelist()
def receive_payment(source_name, target_doc=None):
    # Added by Gagen
    get_order_for_step(source_name, "Payment verified")

    def set_missing_values(source, target):
        target.business_activity = get_default_business_activity()

    doclist = get_mapped_doc(
        "Online Order",
        source_name,
        {
            "Online Order": {"doctype": "Online Order Payment", "validation": {"docstatus": "1", "status": "Ordered"}},
            "field_map": {"online_order": "name", "posting_date": today()}
        },
        target_doc,
        # Added by Gagen
        set_missing_values,
    )

    return doclist
