# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import getdate

from erpnext.training_and_skilling.office_attendance import office_scope_condition, viewer_columns


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date:
		frappe.throw(_("From Date and To Date are required"))
	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date"))

	by_office = filters.group_by == "Office"
	return get_columns(by_office), get_data(filters, by_office)


def get_data(filters, by_office):
	# the offices the user may see (a Dzongkhag Coordinator: their own dzongkhags), narrowed by the
	# Dzongkhag and Office filters
	conditions = office_scope_condition(filters, "a.branch")
	if filters.desuup:
		conditions += " and a.desuup = %(desuup)s"

	if by_office:
		select = "a.branch, max(b.dzongkhag) as dzongkhag, count(distinct a.desuup) as desuups"
		group_by = "a.branch"
		order_by = "dzongkhag, a.branch"
	else:
		select = "a.desuup, max(a.desuup_name) as desuup_name, a.branch, max(b.dzongkhag) as dzongkhag"
		group_by = "a.desuup, a.branch"
		order_by = "dzongkhag, a.branch, desuup_name"

	# heart points are read from the Deployment Entries the attendance created, so the report
	# shows exactly what was added to each Desuup's total
	return frappe.db.sql(
		f"""
		select {select},
			sum(a.status = 'Present') as present_days,
			sum(a.status = 'Absent') as absent_days,
			coalesce(sum(de.heart_points), 0) as heart_points
		from `tabDesuup Attendance` a
		left join `tabBranch` b on b.name = a.branch
		left join `tabDeployment Entry` de on de.desuup_attendance = a.name and de.docstatus = 1
		where a.docstatus = 1 and a.attendance_for = 'Office'
			and a.attendance_date between %(from_date)s and %(to_date)s
			{conditions}
		group by {group_by}
		order by {order_by}
		""",
		filters,
		as_dict=True,
	)


def get_columns(by_office):
	dzongkhag = {"fieldname": "dzongkhag", "label": _("Dzongkhag"), "fieldtype": "Link", "options": "Dzongkhags", "width": 130}
	if by_office:
		columns = [
			{"fieldname": "branch", "label": _("Office (Branch)"), "fieldtype": "Link", "options": "Branch", "width": 220},
			dzongkhag,
			{"fieldname": "desuups", "label": _("Desuups"), "fieldtype": "Int", "width": 100},
		]
	else:
		columns = [
			{"fieldname": "desuup", "label": _("Desuup"), "fieldtype": "Link", "options": "Desuup", "width": 160},
			{"fieldname": "desuup_name", "label": _("Desuup Name"), "fieldtype": "Data", "width": 200},
			{"fieldname": "branch", "label": _("Office (Branch)"), "fieldtype": "Link", "options": "Branch", "width": 200},
			dzongkhag,
		]
	return viewer_columns(
		columns
		+ [
			{"fieldname": "present_days", "label": _("Present Days"), "fieldtype": "Int", "width": 120},
			{"fieldname": "absent_days", "label": _("Absent Days"), "fieldtype": "Int", "width": 120},
			{"fieldname": "heart_points", "label": _("Heart Points"), "fieldtype": "Int", "width": 120},
		]
	)
