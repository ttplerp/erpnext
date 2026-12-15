# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""Settings for event deployments, kept apart from Desuup Settings (training and payments) so the
Deployment Managers can change them without seeing any payment accounts. The Workflow tab shows the
deployment documents in order and the approval steps of any active Workflow on them, read live from
the Workflow records."""

import frappe
from frappe import _
from frappe.model.document import Document

# the Deployment Management card, in the order a deployment goes through them (translated per request)
DEPLOYMENT_STAGES = [
	("Deployment Requisition", "The request for Desuups: event, dates and how many are needed."),
	("Deployment Announcement", "Made from an approved requisition and shown in the Desuung app until the registration deadline."),
	("Deployment Application", "A Desuup applies in the app; the application starts as Applied."),
	(
		"Desuup Deployment",
		"Made from the announcement. Shortlist Applicants picks the earliest applicants (by gender if asked), skipping anyone already accepted for overlapping dates, plus the standbys. On submit the selected become Accepted and are told by SMS and in the app; the Gojay marks daily attendance in the app.",
	),
	("Deployment Withdrawal", "Takes a Desuup off a running deployment and brings in a standby in their place."),
	("Complete Deployment", "Counts each Desuup's Present days and creates their Deployment Entry, which adds the heart points."),
]


class DeploymentSettings(Document):
	pass


@frappe.whitelist()
def get_deployment_workflows():
	"""The deployment stages and, for each, its active approval Workflow (states and transitions)."""
	if not frappe.has_permission("Deployment Settings", "read"):
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	stages = []
	for doctype, description in DEPLOYMENT_STAGES:
		workflow = frappe.get_all(
			"Workflow", filters={"document_type": doctype, "is_active": 1}, pluck="name", limit=1
		)
		stage = frappe._dict(doctype=doctype, description=_(description), workflow=None)
		if workflow:
			wf = frappe.get_doc("Workflow", workflow[0])
			stage.workflow = frappe._dict(
				name=wf.name,
				states=[
					{"state": s.state, "docstatus": s.doc_status, "edit_by": s.allow_edit} for s in wf.states
				],
				transitions=[
					{
						"state": t.state,
						"action": t.action,
						"next_state": t.next_state,
						"allowed": t.allowed,
						"condition": t.condition,
					}
					for t in wf.transitions
				],
			)
		stages.append(stage)
	return stages
