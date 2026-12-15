# Deployment's two settings moved from Desuup Settings (training and payments) to their own
# Deployment Settings. Copy the values across; they are read straight from tabSingles because the
# fields are no longer on Desuup Settings. A value already set in Deployment Settings is kept.

import frappe

FIELDS = ("shortlist_percent", "automark_not_selected")


def execute():
	old = dict(
		frappe.db.sql(
			"select field, value from `tabSingles` where doctype = 'Desuup Settings' and field in %(fields)s",
			{"fields": FIELDS},
		)
	)
	already = dict(
		frappe.db.sql(
			"select field, value from `tabSingles` where doctype = 'Deployment Settings' and field in %(fields)s",
			{"fields": FIELDS},
		)
	)
	values = {f: old[f] for f in FIELDS if old.get(f) not in (None, "") and already.get(f) in (None, "")}
	if values:
		frappe.db.set_single_value("Deployment Settings", values)
