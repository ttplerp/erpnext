# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe import _

# filter fieldname -> Desuup column it narrows
FILTER_FIELDS = {
	"pelsung_cohort": "d.pelsung_cohort",
	"dzongkhag": "d.dzongkhag",
	"batch_number": "d.batch_number",
	"gender": "d.gender",
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	data = get_data(filters)
	return get_columns(), data, None, get_chart(data)


def get_columns():
	return [
		{
			"fieldname": "desuup",
			"label": _("Desuung ID"),
			"fieldtype": "Link",
			"options": "Desuup",
			"width": 120,
		},
		{"fieldname": "desuup_name", "label": _("Full Name"), "fieldtype": "Data", "width": 180},
		{"fieldname": "cid_number", "label": _("CID Number"), "fieldtype": "Data", "width": 120},
		{"fieldname": "gender", "label": _("Gender"), "fieldtype": "Data", "width": 80},
		{"fieldname": "mobile_number", "label": _("Mobile Number"), "fieldtype": "Data", "width": 110},
		{
			"fieldname": "batch_number",
			"label": _("Desuung Batch"),
			"fieldtype": "Link",
			"options": "Desuung Batch",
			"width": 120,
		},
		{
			"fieldname": "dzongkhag",
			"label": _("Dzongkhag"),
			"fieldtype": "Link",
			"options": "Dzongkhags",
			"width": 120,
		},
		{
			"fieldname": "present_dzongkhag",
			"label": _("Present Dzongkhag"),
			"fieldtype": "Link",
			"options": "Dzongkhags",
			"width": 130,
		},
		{
			"fieldname": "pelsung_cohort",
			"label": _("Pelsung Cohort"),
			"fieldtype": "Link",
			"options": "Pelsung Cohort",
			"width": 150,
		},
		{"fieldname": "cohort_from", "label": _("Cohort From"), "fieldtype": "Date", "width": 100},
		{"fieldname": "cohort_to", "label": _("Cohort To"), "fieldtype": "Date", "width": 100},
		{
			"fieldname": "eligible_for_dgrk",
			"label": _("Eligible for DGRK"),
			"fieldtype": "Check",
			"width": 90,
		},
	]


def get_data(filters):
	conditions = "".join(
		f" and {column} = %({key})s" for key, column in FILTER_FIELDS.items() if filters.get(key)
	)
	return frappe.db.sql(
		f"""
		select d.name as desuup, d.desuup_name, d.cid_number, d.gender, d.mobile_number,
			d.batch_number, d.dzongkhag, d.present_dzongkhag, d.pelsung_cohort,
			pc.from_date as cohort_from, pc.to_date as cohort_to, d.eligible_for_dgrk
		from `tabDesuup` d
		left join `tabPelsung Cohort` pc on pc.name = d.pelsung_cohort
		where ifnull(d.pelsung_cohort, '') != '' {conditions}
		order by pc.from_date desc, d.pelsung_cohort, d.desuup_name
		""",
		filters,
		as_dict=True,
	)


def get_chart(data):
	"""Bar chart of how many Desuups chose each cohort, newest cohort first."""
	if not data:
		return None
	counts = {}
	for row in data:
		counts[row.pelsung_cohort] = counts.get(row.pelsung_cohort, 0) + 1
	return {
		"data": {
			"labels": list(counts),
			"datasets": [{"name": _("Desuups"), "values": list(counts.values())}],
		},
		"type": "bar",
	}
