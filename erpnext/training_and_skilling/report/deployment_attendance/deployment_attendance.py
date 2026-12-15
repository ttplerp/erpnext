# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""Attendance the Gojays mark in the app for event deployments (Desuup Deployment) only. Trainee,
OJT, Production and Office attendance are not read. Read-only: nothing is changed."""

import frappe
from frappe import _
from frappe.utils import add_days, date_diff, getdate, today

# a deployment's attendance: marked in the app against a Desuup Deployment
DEPLOYMENT_ONLY = "a.docstatus = 1 and a.attendance_for = 'Deployment' and a.reference_doctype = 'Desuup Deployment'"


def execute(filters=None):
	filters = frappe._dict(filters or {})
	if not filters.from_date or not filters.to_date:
		frappe.throw(_("From Date and To Date are required"))
	if getdate(filters.from_date) > getdate(filters.to_date):
		frappe.throw(_("From Date cannot be after To Date"))

	if filters.group_by == "Date":
		return get_date_columns(), get_by_date(filters)
	return get_desuup_columns(), get_by_desuup(filters)


def get_conditions(filters):
	conditions = ""
	if filters.deployment:
		conditions += " and a.reference_name = %(deployment)s"
	if filters.desuup:
		conditions += " and a.desuup = %(desuup)s"
	return conditions


def get_by_desuup(filters):
	return frappe.db.sql(
		f"""
		select a.desuup, max(a.desuup_name) as desuup_name,
			a.reference_name as deployment, max(d.deployment_code) as deployment_code,
			sum(a.status = 'Present') as present, sum(a.status = 'Absent') as absent,
			sum(a.status = 'On Leave') as on_leave, sum(a.status = 'Half Day') as half_day,
			count(*) as marked
		from `tabDesuup Attendance` a
		left join `tabDesuup Deployment` d on d.name = a.reference_name
		where {DEPLOYMENT_ONLY}
			and a.attendance_date between %(from_date)s and %(to_date)s
			{get_conditions(filters)}
		group by a.desuup, a.reference_name
		order by a.reference_name, desuup_name
		""",
		filters,
		as_dict=True,
	)


def get_by_date(filters):
	"""One row per day per deployment, from its start (or From Date) to its end, To Date or today,
	whichever is first: the Desuups enrolled that day (as the Gojay's list in the app shows them)
	against how many were marked."""
	from_date, to_date = getdate(filters.from_date), min(getdate(filters.to_date), getdate(today()))
	if from_date > to_date:
		return []

	dep_conditions = " and name = %(deployment)s" if filters.deployment else ""
	deployments = frappe.db.sql(
		f"""
		select name, deployment_code, start_date, end_date from `tabDesuup Deployment`
		where docstatus = 1 and start_date <= %(to_date)s and end_date >= %(from_date)s {dep_conditions}
		order by start_date, name
		""",
		dict(filters, from_date=from_date, to_date=to_date),
		as_dict=True,
	)
	if not deployments:
		return []
	names = [d.name for d in deployments]

	marked = {}
	for row in frappe.db.sql(
		f"""
		select a.attendance_date, a.reference_name,
			sum(a.status = 'Present') as present, sum(a.status = 'Absent') as absent,
			sum(a.status in ('On Leave', 'Half Day')) as other, count(*) as marked
		from `tabDesuup Attendance` a
		where {DEPLOYMENT_ONLY}
			and a.reference_name in %(names)s
			and a.attendance_date between %(from_date)s and %(to_date)s
			{" and a.desuup = %(desuup)s" if filters.desuup else ""}
		group by a.attendance_date, a.reference_name
		""",
		{"names": names, "from_date": from_date, "to_date": to_date, "desuup": filters.desuup},
		as_dict=True,
	):
		marked[(getdate(row.attendance_date), row.reference_name)] = row

	items = {}
	for item in frappe.db.sql(
		f"""
		select parent, from_date, to_date from `tabDeployment Item`
		where parent in %(names)s {" and desuup = %(desuup)s" if filters.desuup else ""}
		""",
		{"names": names, "desuup": filters.desuup},
		as_dict=True,
	):
		items.setdefault(item.parent, []).append(item)

	data = []
	for dep in deployments:
		start, end = max(from_date, getdate(dep.start_date)), min(to_date, getdate(dep.end_date))
		for offset in range(date_diff(end, start) + 1):
			day = getdate(add_days(start, offset))
			enrolled = sum(
				1
				for i in items.get(dep.name, [])
				if i.from_date and i.to_date and getdate(i.from_date) <= day <= getdate(i.to_date)
			)
			m = marked.get((day, dep.name)) or frappe._dict(present=0, absent=0, other=0, marked=0)
			if not enrolled and not m.marked:
				continue
			data.append(
				{
					"attendance_date": day,
					"deployment": dep.name,
					"deployment_code": dep.deployment_code,
					"enrolled": enrolled,
					"present": m.present,
					"absent": m.absent,
					"other": m.other,
					"unmarked": max(enrolled - m.marked, 0),
				}
			)
	return data


def get_desuup_columns():
	return [
		{"fieldname": "desuup", "label": _("Desuup"), "fieldtype": "Link", "options": "Desuup", "width": 150},
		{"fieldname": "desuup_name", "label": _("Desuup Name"), "fieldtype": "Data", "width": 180},
		{"fieldname": "deployment", "label": _("Deployment"), "fieldtype": "Link", "options": "Desuup Deployment", "width": 160},
		{"fieldname": "deployment_code", "label": _("Deployment Code"), "fieldtype": "Data", "width": 180},
		{"fieldname": "present", "label": _("Present"), "fieldtype": "Int", "width": 90},
		{"fieldname": "absent", "label": _("Absent"), "fieldtype": "Int", "width": 90},
		{"fieldname": "on_leave", "label": _("On Leave"), "fieldtype": "Int", "width": 90},
		{"fieldname": "half_day", "label": _("Half Day"), "fieldtype": "Int", "width": 90},
		{"fieldname": "marked", "label": _("Days Marked"), "fieldtype": "Int", "width": 110},
	]


def get_date_columns():
	return [
		{"fieldname": "attendance_date", "label": _("Date"), "fieldtype": "Date", "width": 110},
		{"fieldname": "deployment", "label": _("Deployment"), "fieldtype": "Link", "options": "Desuup Deployment", "width": 160},
		{"fieldname": "deployment_code", "label": _("Deployment Code"), "fieldtype": "Data", "width": 180},
		{"fieldname": "enrolled", "label": _("Enrolled"), "fieldtype": "Int", "width": 90},
		{"fieldname": "present", "label": _("Present"), "fieldtype": "Int", "width": 90},
		{"fieldname": "absent", "label": _("Absent"), "fieldtype": "Int", "width": 90},
		{"fieldname": "other", "label": _("On Leave / Half Day"), "fieldtype": "Int", "width": 140},
		{"fieldname": "unmarked", "label": _("Unmarked"), "fieldtype": "Int", "width": 100},
	]
