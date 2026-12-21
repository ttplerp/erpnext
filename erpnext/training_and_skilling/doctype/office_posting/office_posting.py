# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""A Desuup's membership of an office, for daily office attendance (not event deployments).
Members are added and removed by the office's coordinator in the mobile app; the desk is read-only."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import formatdate, get_link_to_form, getdate

from erpnext.training_and_skilling.office_attendance import SUPER_ADMIN_ROLES, end_membership, get_posting_status


class OfficePosting(Document):
	def validate(self):
		if not self.flags.via_office_app:
			frappe.throw(
				_("Office members are added and removed by the office's coordinator in the mobile app"),
				frappe.PermissionError,
			)
		if self.to_date and getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("Member Until cannot be before Member From"))
		self.validate_overlap()
		self.validate_marked_days()
		self.status = get_posting_status(self.from_date, self.to_date)

	def validate_overlap(self):
		"""A Desuup is stationed at one office at a time."""
		overlap = frappe.db.sql(
			"""
			select name, branch from `tabOffice Posting`
			where desuup = %(desuup)s and name != %(name)s
				and from_date <= %(to_date)s
				and (to_date is null or to_date >= %(from_date)s)
			limit 1
			""",
			{
				"desuup": self.desuup,
				"name": self.name or "",
				"from_date": self.from_date,
				"to_date": self.to_date or "9999-12-31",
			},
			as_dict=True,
		)
		if overlap:
			frappe.throw(
				_("{0} is already a member of {1} in this period ({2}). That office's coordinator must remove them first.").format(
					self.desuup_name or self.desuup,
					overlap[0].branch,
					get_link_to_form("Office Posting", overlap[0].name),
				)
			)

	def validate_marked_days(self):
		"""Attendance already marked under this posting must stay inside it."""
		if self.is_new():
			return
		first_day, last_day, branch = frappe.db.sql(
			"""
			select min(attendance_date), max(attendance_date), max(branch)
			from `tabDesuup Attendance`
			where reference_doctype = 'Office Posting' and reference_name = %(name)s and docstatus = 1
			""",
			{"name": self.name},
		)[0]
		if not first_day:
			return
		if branch != self.branch:
			frappe.throw(
				_("Attendance has been marked at {0} under this posting, so the office cannot be changed.").format(
					branch
				)
			)
		if getdate(first_day) < getdate(self.from_date) or (
			self.to_date and getdate(last_day) > getdate(self.to_date)
		):
			frappe.throw(
				_("Attendance is marked from {0} to {1} under this posting, so the dates must cover those days.").format(
					formatdate(first_day), formatdate(last_day)
				)
			)

	def on_trash(self):
		# Desuup Attendance is the only record that links to an Office Posting, so this check stands in
		# for Frappe's site-wide link scan, which end_membership skips (force=True) because it is slow.
		# Like that scan, it refuses while any draft or submitted attendance points here.
		if frappe.db.exists(
			"Desuup Attendance",
			{"reference_doctype": "Office Posting", "reference_name": self.name, "docstatus": ("<", 2)},
		):
			frappe.throw(
				_("Attendance has been marked under this membership, so it cannot be deleted. The coordinator can remove the member in the app instead.")
			)


@frappe.whitelist()
def remove_from_office(posting):
	"""Super Admin fallback for an office with no coordinator: end the membership as the coordinator's
	Remove would (last day = yesterday, or the last day already marked)."""
	frappe.only_for(SUPER_ADMIN_ROLES)
	ended = end_membership(posting, frappe.utils.add_days(frappe.utils.today(), -1))
	return {"last_day": ended.to_date if ended else None}
