# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""Makes a Desuup (by DS number) the coordinator of one office: in the mobile app they keep the
office's member list and take its daily attendance. No Frappe role or user account is created;
the mobile API checks this record on every call."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_days, get_link_to_form, getdate, today

from erpnext.training_and_skilling.office_attendance import end_membership


class OfficeCoordinatorAssignment(Document):
	def validate(self):
		if self.to_date and getdate(self.to_date) < getdate(self.from_date):
			frappe.throw(_("To Date cannot be before From Date"))
		if self.to_date and getdate(self.to_date) < getdate(today()):
			self.active = 0
		if self.active:
			self.warn_if_not_ready()

	def on_update(self):
		if self.active:
			self.end_overlapping_assignments()
			self.end_memberships_elsewhere()

	def end_memberships_elsewhere(self):
		"""A Desuup belongs to one office at a time: becoming coordinator here ends their membership
		of any other office's list (kept up to the last day already marked there)."""
		for posting in frappe.db.sql(
			"""
			select name, branch from `tabOffice Posting`
			where desuup = %(desuup)s and branch != %(branch)s
				and (to_date is null or to_date >= %(from_date)s)
			""",
			{"desuup": self.desuup, "branch": self.branch, "from_date": self.from_date},
			as_dict=True,
		):
			end_membership(posting.name, add_days(self.from_date, -1))
			frappe.msgprint(
				_("{0} has been removed from the member list of {1}.").format(
					self.desuup_name or self.desuup, posting.branch
				),
				indicator="orange",
			)

	def end_overlapping_assignments(self):
		"""The Super Admin can change any office's coordinator at any time, so the assignment being
		saved always wins: any other active assignment for the same office, or for the same Desuup at
		another office, is ended for this period instead of blocking the save."""
		others = frappe.db.sql(
			"""
			select name, desuup_name, branch, from_date from `tabOffice Coordinator Assignment`
			where name != %(name)s and active = 1
				and (branch = %(branch)s or desuup = %(desuup)s)
				and from_date <= %(to_date)s
				and (to_date is null or to_date >= %(from_date)s)
			""",
			{
				"name": self.name,
				"branch": self.branch,
				"desuup": self.desuup,
				"from_date": self.from_date,
				"to_date": self.to_date or "9999-12-31",
			},
			as_dict=True,
		)
		day_before = getdate(add_days(self.from_date, -1))
		for other in others:
			if getdate(other.from_date) <= day_before:
				# it began earlier: it now ends the day before this one starts
				frappe.db.set_value(
					"Office Coordinator Assignment",
					other.name,
					{"to_date": day_before, "active": 1 if day_before >= getdate(today()) else 0},
				)
			else:
				# it would begin inside this one's period: switch it off
				frappe.db.set_value("Office Coordinator Assignment", other.name, "active", 0)
			frappe.msgprint(
				_("Ended {0}: {1} at {2}").format(
					get_link_to_form("Office Coordinator Assignment", other.name), other.desuup_name, other.branch
				),
				title=_("Previous coordinator assignment ended"),
				indicator="orange",
			)

	def warn_if_not_ready(self):
		cid = self.cid_number or frappe.db.get_value("Desuup", self.desuup, "cid_number")
		if not cid or not frappe.db.exists("User", cid):
			frappe.msgprint(
				_("{0} has no mobile app login yet, so they cannot take attendance until one is created.").format(
					self.desuup_name or self.desuup
				),
				indicator="orange",
			)
