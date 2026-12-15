# Office attendance: the Dzongkhag Coordinator role sees the Coordinator Assignment list and the
# office reports for the offices of its own dzongkhags (from the user's User Permissions on
# Dzongkhags). Created before the doctypes sync, since their permissions name the role.

import frappe

ROLE = "Dzongkhag Coordinator"


def execute():
	if frappe.db.exists("Role", ROLE):
		return
	frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(ignore_permissions=True)
