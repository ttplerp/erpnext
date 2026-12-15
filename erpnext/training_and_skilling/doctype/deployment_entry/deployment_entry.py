# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

class DeploymentEntry(Document):
    def validate(self):
        # Office entries come from daily office attendance and have no Desuup Deployment behind them;
        # every other entry still needs both links (Frappe 14 does not enforce mandatory_depends_on on the server)
        if self.type_of_deployment != "Office":
            for fieldname in ("desuup_deployment", "complete_deployment"):
                if not self.get(fieldname):
                    frappe.throw(_("{0} is mandatory").format(self.meta.get_label(fieldname)))

    def on_submit(self):
        self.update_points()

    def update_points(self):
        if flt(self.heart_points) > 0 and self.points_updated == 0:
            d = frappe.get_doc("Desuup", self.desuup)
            new_point = flt(d.heart_points) + flt(self.heart_points)
            self.db_set("points_updated", 1, update_modified=False)
            d.db_set("heart_points", new_point, update_modified=False )

    def on_cancel(self):
        self.cancel_points()

    def cancel_points(self):
        if flt(self.heart_points) > 0 and self.points_updated == 1:
            d = frappe.get_doc("Desuup", self.desuup)
            new_point = flt(d.heart_points) - flt(self.heart_points)
            d.db_set("heart_points", new_point, update_modified=False )
