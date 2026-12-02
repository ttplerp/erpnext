# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.contacts.doctype.address.address import get_company_address
from frappe.desk.notifications import clear_doctype_notifications
from frappe.model.mapper import get_mapped_doc
from frappe.model.utils import get_fetch_values
from frappe.utils import cint, flt
from frappe import _, qb, throw, bold
from erpnext.controllers.accounts_controller import get_taxes_and_charges
# from erpnext.controllers.selling_controller import SellingController
from erpnext.stock.doctype.batch.batch import set_batch_nos
from frappe.model.document import Document


class BulkSalesReturn(Document):
	# def validate(self):
	# 	# self.set_status()
	# 	self.so_required()
	# 	self.validate_warehouse()
	# 	self.validate_uom_is_integer("stock_uom", "stock_qty")
	# 	self.validate_uom_is_integer("uom", "qty")
	# 	set_batch_nos(self, "warehouse", throw=True)
	# 	self.update_current_stock()
		# self.reset_default_field_value("set_warehouse", "items", "warehouse")

	def so_required(self):
		"""check in manage account if sales order required or not"""
		if frappe.db.get_value("Selling Settings", None, "so_required") == "Yes":
			for d in self.get("items"):
				if not d.against_sales_order:
					frappe.throw(_("Sales Order required for Item {0}").format(d.item_code))

	def validate_warehouse(self):
		for d in self.get("items"):
			if not d.warehouse and frappe.db.get_value("Item", d.item_code, "is_stock_item") == 1:
				frappe.throw(_("Warehouse required for stock Item {0}").format(d.item_code))

	def update_current_stock(self):
		if self.get("_action") and self._action != "update_after_submit":
			for d in self.get("items"):
				d.actual_qty = frappe.db.get_value(
					"Bin", {"item_code": d.item_code, "warehouse": self.warehouse}, "actual_qty"
				)
	
	def on_submit(self):
		self.submit_sales_return()
			
	def on_cancel(self):
		"""
		Cancel all Delivery Note returns created from this Bulk Sales Return.
		"""
		# Get all unique original Delivery Notes
		original_dns = {row.delivery_note for row in self.items if row.delivery_note}

		for dn_name in original_dns:
			# Find submitted returns
			return_dns = frappe.get_all(
				"Delivery Note",
				filters={
					"return_against": dn_name,
					"is_return": 1,
					"docstatus": 1
				},
				pluck="name"
			)

			# Cancel each return Delivery Note
			for rdn in return_dns:
				doc = frappe.get_doc("Delivery Note", rdn)
				doc.flags.ignore_permissions = True
				if doc.docstatus == 0:
					doc.delete()
				elif doc.docstatus == 1:
					doc.cancel()
		self.sales_return_created = 0
		self.sales_return_submitted = 0
		self.successful = 0
		self.failed = 0

	def submit_sales_return(self):
		self.check_permission("write")

		dn_list = self.get_sales_return_list(ss_status=0)

		if not dn_list:
			frappe.msgprint(_("No draft Sales Return Delivery Notes found."))
			return

		if len(dn_list) > 1:
			frappe.enqueue(
				submit_sales_return_for_dn,
				queue="long",
				timeout=600,
				enqueue_after_commit=True,
				sales_return=self.name,
				dn_list=[dn[0] for dn in dn_list],
			)
		else:
			submit_sales_return_for_dn(
				sales_return=self.name,
				dn_list=[dn[0] for dn in dn_list],
				publish_progress=False,
			)


	def get_sales_return_list(self, ss_status, as_dict=False):
		return frappe.db.sql(
			"""
			SELECT name
			FROM `tabDelivery Note`
			WHERE docstatus = %s
			AND is_return = 1
			AND bulk_sales_return = %s
			""",
			(ss_status, self.name),
			as_dict=as_dict,
		)

	@frappe.whitelist()
	def create_sales_return(self):
		"""
			Creates salary slip for selected employees if already not created
		"""
		self.check_permission('write')
		dn_list = [d.delivery_note for d in self.get("items")]

		
		if dn_list:
			args = frappe._dict({
				"bulk_sales_return": self.name,
				"items": []
			})

		if len(dn_list) > 1:
			frappe.enqueue(create_sales_return_for_dn, timeout=600, sales_return=dn_list, args=args)
		else:
			create_sales_return_for_dn(dn_list, args, publish_progress=False)
			# since this method is called via frm.call this doc needs to be updated manually
		self.reload()
		
@frappe.whitelist()
def submit_sales_return_for_dn(
    sales_return,
    dn_list,
    publish_progress=True
):
    sales_return = frappe.get_doc(
        "Bulk Sales Return", sales_return
    )

    submitted_dn = []
    not_submitted_dn = []

    frappe.flags.via_bulk_sales_return = True

    total_count = len(dn_list)

    try:
        for count, dn_name in enumerate(dn_list, start=1):

            savepoint = f"sales_return_{count}"
            frappe.db.savepoint(savepoint)

            try:
                dn_obj = frappe.get_doc(
                    "Delivery Note", dn_name
                )

                if dn_obj.docstatus != 0:
                    continue

                dn_obj.submit()

                submitted_dn.append(dn_name)

            except Exception:
                frappe.db.rollback(save_point=savepoint)

                not_submitted_dn.append(dn_name)

                frappe.log_error(
                    title=f"Sales Return Submission Failed: {dn_name}",
                    message=frappe.get_traceback()
                )

            if publish_progress and total_count:
                frappe.publish_progress(
                    count * 100 / total_count,
                    title=_("Submitting Sales Return..."),
                    description=(
                        f"Processing {dn_name} "
                        f"[{count}/{total_count}]"
                    ),
                )

        # Check all linked return Delivery Notes,
        # not just the ones selected in this batch.
        pending_count = frappe.db.count(
            "Delivery Note",
            {
                "bulk_sales_return": sales_return.name,
                "is_return": 1,
                "docstatus": 0,
            }
        )

        sales_return.db_set(
            "sales_return_submitted",
            1 if pending_count == 0 and not not_submitted_dn else 0
        )

        if not_submitted_dn:
            frappe.log_error(
                title="Bulk Sales Return Submission Summary",
                message=(
                    f"Bulk Sales Return: {sales_return.name}\n"
                    f"Failed Delivery Notes: {not_submitted_dn}"
                ),
            )

        sales_return.reload()

        return {
            "submitted": submitted_dn,
            "failed": not_submitted_dn,
        }

    finally:
        frappe.flags.via_bulk_sales_return = False
		
@frappe.whitelist()
def get_delivery_note(customer, branch, warehouse, from_date, to_date):
	data = frappe.db.sql('''
		SELECT distinct dn.name, dn.posting_date, dni.item_code, dni.item_name, dni.qty, dni.uom, dni.rate, dni.amount, dni.is_volumetric, dni.gross_vehicle_weight,
			dni.warehouse, dni.against_sales_order, dni.others_equipment, dni.vehicle_number, dni.tare_weight, dni.volumetric_weight
		FROM `tabDelivery Note` dn
		JOIN `tabDelivery Note Item` dni ON dni.parent = dn.name
		WHERE dn.docstatus = 1
		  AND dn.customer = %(customer)s
		  AND dn.branch = %(branch)s
		  AND dn.set_warehouse = %(warehouse)s
		  AND dn.posting_date BETWEEN %(from_date)s AND %(to_date)s
		  AND dn.status = "To Bill"
		  AND dn.is_return != 1
		ORDER BY dn.posting_date
	''', {
		"customer": customer,
		"branch": branch,
		"warehouse": warehouse,
		"from_date": from_date,
		"to_date": to_date
	}, as_dict=True)

	if not data:
		frappe.throw(_("No Delivery Note for set parameters"))

	return data

def create_sales_return_for_dn(sales_return, args, title=None, publish_progress=True):
	from erpnext.controllers.sales_and_purchase_return import make_return_doc
	sales_return_exists_for = get_existing_sales_return(sales_return, args)
	count=0
	successful = 0
	failed = 0
	bulk_sales_return = frappe.get_doc("Bulk Sales Return", args.bulk_sales_return)

	# payroll_entry.set('employees_failed', [])
	refresh_interval = 25
	total_count = len(set(sales_return))
	grouped_items = {}
	for dn in bulk_sales_return.get("items"):
		if dn.delivery_note in sales_return and dn.delivery_note not in sales_return_exists_for:
			grouped_items.setdefault(dn.delivery_note, []).append(dn)
		else:
			frappe.throw(f"Sales Return exists for: {dn.delivery_note}")

	for delivery_note, items in grouped_items.items():
		ss = None

		try:
			ss = make_return_doc("Delivery Note", delivery_note)
			dn_item_map = {
				row.item_code: row
				for row in items
			}

			filtered_items = [
				row for row in ss.items
				if row.item_code in dn_item_map
			]

			ss.set("items", filtered_items)
			ss.is_return = 1
			ss.return_against = delivery_note
			ss.branch = bulk_sales_return.branch
			ss.bulk_sales_return = bulk_sales_return.name
			ss.run_method("set_missing_values")

			for row in ss.items:
				return_item = dn_item_map[row.item_code]
				if row.is_volumetric == 1:
					row.volumetric_weight = flt(return_item.volumetric_weight)
					# row.qty = flt(row.volumetric_weight)
					row.gross_vehicle_weight = 0
					row.tare_weight = 0
				else:
					if flt(row.gross_vehicle_weight) > 0 and flt(row.tare_weight) > 0:
						# row.qty = flt(row.gross_vehicle_weight) - flt(row.tare_weight)
						row.volumetric_weight = 0
						row.gross_vehicle_weight = return_item.gross_vehicle_weight
						row.tare_weight = return_item.tare_weight
				row.amount = row.qty * row.rate
				# row.qty = flt(row.qty) * -1
				# row.stock_qty = flt(row.qty) * flt(row.conversion_factor or 1)

			# ss.run_method("validate")
			ss.run_method("calculate_taxes_and_totals")
			ss.insert()

			successful += 1

			# Update the Bulk Sales Return child rows
			for dn in items:
				frappe.db.set_value(
					"Bulk Sales Return Items",
					dn.name,
					"return_delivery_note",
					ss.name,
				)

		except Exception:
			failed += 1
			frappe.log_error(
				title=f"Sales Return Failed: {delivery_note}",
				message=frappe.get_traceback(),
			)
			raise

		if publish_progress:
			show_progress = (
				count <= refresh_interval
				or refresh_interval > total_count
				or count % refresh_interval == 0
				or count > total_count - refresh_interval
			)

			if show_progress:
				description = (
					f" Processing {ss.name if ss else delivery_note}"
					f" [{count}/{total_count}]"
				)

				frappe.publish_progress(
					count * 100 / len(set(sales_return) - set(sales_return_exists_for)),
					title=title if title else _("Creating Sales Return..."),
					description=description,
				)

	bulk_sales_return.db_set(
		"sales_return_created", 0 if failed else 1
	)

	bulk_sales_return.db_set(
		"successful",
		cint(bulk_sales_return.successful) + cint(successful)
	)

	bulk_sales_return.db_set(
		"failed",
		cint(bulk_sales_return.number_of_items)
		- cint(bulk_sales_return.successful)
	)

	bulk_sales_return.reload()

def get_existing_sales_return(sales_return, args):
	placeholders = ", ".join(["%s"] * len(sales_return))

	query = f"""
		select distinct name
		from `tabDelivery Note`
		where docstatus != 2
			and is_return = 1
			and return_against in ({placeholders})
	"""

	return frappe.db.sql_list(query, sales_return)
