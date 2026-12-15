# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.utils import cint, getdate, today

from erpnext.training_and_skilling.office_attendance import office_scope_condition, viewer_columns


def execute(filters=None):
	filters = frappe._dict(filters or {})
	on_date = getdate(filters.date or today())
	return get_columns(), get_data(on_date, cint(filters.only_unmarked), filters)


def get_data(on_date, only_unmarked, filters):
	# the offices the user may see (a Dzongkhag Coordinator: their own dzongkhags), narrowed by the
	# Dzongkhag and Office filters
	values = {"on_date": on_date, "branch": filters.branch, "dzongkhag": filters.dzongkhag}
	scope = office_scope_condition(values, "op.branch")

	# one row per office with Desuups stationed there on the date; a Desuup has at most one
	# submitted attendance per date, so the join does not multiply rows
	offices = frappe.db.sql(
		f"""
		select op.branch,
			max(b.dzongkhag) as dzongkhag,
			count(*) as stationed,
			count(a.name) as marked,
			coalesce(sum(a.attendance_for = 'Office' and a.status = 'Present'), 0) as present,
			coalesce(sum(a.attendance_for = 'Office' and a.status = 'Absent'), 0) as absent
		from `tabOffice Posting` op
		left join `tabBranch` b on b.name = op.branch
		left join `tabDesuup Attendance` a
			on a.desuup = op.desuup and a.attendance_date = %(on_date)s and a.docstatus = 1
		where op.from_date <= %(on_date)s
			and (op.to_date is null or op.to_date >= %(on_date)s)
			{scope}
		group by op.branch
		order by dzongkhag, op.branch
		""",
		values,
		as_dict=True,
	)
	if not offices:
		return []

	coordinators = {}
	for row in frappe.db.sql(
		"""
		select branch, desuup, desuup_name from `tabOffice Coordinator Assignment`
		where active = 1 and from_date <= %(on_date)s
			and (to_date is null or to_date >= %(on_date)s)
		order by from_date
		""",
		{"on_date": on_date},
		as_dict=True,
	):
		coordinators[row.branch] = row

	holidays = get_branches_on_holiday([o.branch for o in offices], on_date)

	data = []
	for o in offices:
		on_holiday = o.branch in holidays
		unmarked = o.stationed - o.marked
		if only_unmarked and (on_holiday or not unmarked):
			continue
		coordinator = coordinators.get(o.branch) or frappe._dict()
		if on_holiday:
			remark = _("Holiday")
		elif not coordinator:
			remark = _("No coordinator")
		else:
			remark = ""
		data.append(
			{
				"branch": o.branch,
				"dzongkhag": o.dzongkhag,
				"coordinator": coordinator.desuup,
				"coordinator_name": coordinator.desuup_name,
				"stationed": o.stationed,
				"marked": o.marked,
				"present": o.present,
				"absent": o.absent,
				"unmarked": unmarked,
				"remark": remark,
			}
		)
	return data


def get_branches_on_holiday(branches, on_date):
	"""Branches for which the date is a holiday: the Branch's Holiday List, else its Company's
	default Holiday List, else Saturday and Sunday."""
	branch_rows = frappe.db.sql(
		"select name, holiday_list, company from `tabBranch` where name in %(branches)s",
		{"branches": branches},
		as_dict=True,
	)
	company_lists = dict(frappe.db.sql("select name, default_holiday_list from `tabCompany`"))
	holiday_list_of = {b.name: b.holiday_list or company_lists.get(b.company) for b in branch_rows}

	lists_in_use = [hl for hl in set(holiday_list_of.values()) if hl]
	lists_off_today = set()
	if lists_in_use:
		lists_off_today = {
			row[0]
			for row in frappe.db.sql(
				"select distinct parent from `tabHoliday` where parent in %(lists)s and holiday_date = %(on_date)s",
				{"lists": lists_in_use, "on_date": on_date},
			)
		}

	is_weekend = on_date.weekday() >= 5
	return {
		branch
		for branch, holiday_list in holiday_list_of.items()
		if ((holiday_list in lists_off_today) if holiday_list else is_weekend)
	}


def get_columns():
	return viewer_columns([
		{"fieldname": "branch", "label": _("Office (Branch)"), "fieldtype": "Link", "options": "Branch", "width": 200},
		{"fieldname": "dzongkhag", "label": _("Dzongkhag"), "fieldtype": "Link", "options": "Dzongkhags", "width": 130},
		{"fieldname": "coordinator", "label": _("Coordinator"), "fieldtype": "Link", "options": "Desuup", "width": 150},
		{"fieldname": "coordinator_name", "label": _("Coordinator Name"), "fieldtype": "Data", "width": 180},
		{"fieldname": "stationed", "label": _("Stationed"), "fieldtype": "Int", "width": 100},
		{"fieldname": "marked", "label": _("Marked"), "fieldtype": "Int", "width": 90},
		{"fieldname": "present", "label": _("Present"), "fieldtype": "Int", "width": 90},
		{"fieldname": "absent", "label": _("Absent"), "fieldtype": "Int", "width": 90},
		{"fieldname": "unmarked", "label": _("Unmarked"), "fieldtype": "Int", "width": 100},
		{"fieldname": "remark", "label": _("Remark"), "fieldtype": "Data", "width": 140},
	])
