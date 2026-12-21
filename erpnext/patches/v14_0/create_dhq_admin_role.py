# DHQ Admin: the De-suung HQ administrator. Runs the online shop, deployments and office attendance
# without System Manager. This creates the role with its permissions and report access, and the Role
# Profile and Module Profile to give a user. It does not create a user: whoever creates one must also
# add a User Permission on Company "De-suung HQ", which is what keeps them out of DSP's records.
# Anything that already exists is left as it is, so changes made in the desk are not overwritten.

import frappe
from frappe.permissions import rights, setup_custom_perms

ROLE = "DHQ Admin"

VIEW = ("read", "report", "export", "print")
MASTER = VIEW + ("write", "create")
SUBMIT = MASTER + ("submit", "cancel")
AMEND = SUBMIT + ("amend",)
SETTINGS = ("read", "write", "export")

PERMISSIONS = {
	# online shop
	"Online Order": SUBMIT,
	"Online Order Payment": SUBMIT,
	"Online Shopping Settings": SETTINGS,
	"Pickup Location": MASTER,
	# deployments
	"Category of Deployment": MASTER,
	"Complete Deployment": AMEND,
	"Deployment Announcement": AMEND,
	"Deployment Entry": VIEW,
	"Deployment Requisition": AMEND,
	"Deployment Settings": SETTINGS,
	"Deployment Withdrawal": AMEND,
	"Desuup Deployment": AMEND,
	"Type of Event": MASTER,
	# office attendance
	"Office Coordinator Assignment": MASTER,
	"Office Posting": VIEW,
	# member services
	"Dress Requisition": AMEND,
	"Pelsung Cohort": MASTER,
	"Questionaire": AMEND,
	"Survey Response": VIEW,
	"Vacancy": MASTER,
	"Village": MASTER,
}

# report -> roles that get it along with DHQ Admin, beyond the report's own
REPORTS = {
	"Deployment Attendance": (),
	"Desuup Deployment": ("Deployment Chief", "Deployment Manager"),
	"Office Attendance Summary": (),
	"Survey Report": (),
	"Unmarked Offices": (),
}

PROFILE_ROLES = (
	"Employee",
	ROLE,
	"Prepared Report User",
	"Stock Manager",
	"Stock User",
	"Stock Master",
	"Stock User (other)",
	"Item Manager",
	"Purchase Manager",
	"Purchase User",
	"Purchase Master Manager",
	"MR Manager",
	"MR User",
	"MR Creator",
	"Sales Manager",
	"Sales User",
	"Sales Master Manager",
	"Desuung Sales",
	"Accounts Manager",
	"Accounts User",
	"Asset Manager",
	"Asset User",
	"HR Manager",
	"HR User",
	"HR Master",
)

BLOCKED_MODULES = (
	"Budget",
	"cms",
	"Core",
	"eNote",
	"ERPNext Integrations",
	"Maintenance",
	"Training And Skilling",
)


def execute():
	create_role()
	for doctype, allowed in PERMISSIONS.items():
		add_doctype_permission(doctype, allowed)
	for report, other_roles in REPORTS.items():
		add_report_access(report, (*other_roles, ROLE))
	create_role_profile()
	create_module_profile()


def create_role():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def add_doctype_permission(doctype, allowed):
	if not frappe.db.exists("DocType", doctype):
		return
	# custom permissions replace the standard ones, so the other roles' rows are copied over first
	setup_custom_perms(doctype)
	key = {"parent": doctype, "role": ROLE, "permlevel": 0, "if_owner": 0}
	if frappe.db.exists("Custom DocPerm", key):
		return
	perm = frappe.new_doc("Custom DocPerm")
	perm.update(key)
	# set every right, because some default to 1
	perm.update({right: int(right in allowed) for right in rights})
	perm.insert(ignore_permissions=True)


def add_report_access(report, new_roles):
	if not frappe.db.exists("Report", report):
		return
	existing = frappe.db.get_value("Custom Role", {"report": report})
	if existing:
		doc = frappe.get_doc("Custom Role", existing)
		roles = [row.role for row in doc.roles]
	else:
		# a Custom Role replaces the report's own roles, so start from those
		doc = frappe.new_doc("Custom Role")
		doc.report = report
		roles = frappe.get_all(
			"Has Role", filters={"parenttype": "Report", "parent": report}, pluck="role", order_by="idx"
		)
		if not roles:
			# open to everyone who can read its doctype; naming one role would lock the others out
			return
		for role in roles:
			doc.append("roles", {"role": role})
	missing = [role for role in new_roles if role not in roles and frappe.db.exists("Role", role)]
	if not missing:
		return
	for role in missing:
		doc.append("roles", {"role": role})
	doc.save(ignore_permissions=True)


def create_role_profile():
	if frappe.db.exists("Role Profile", ROLE):
		return
	profile = frappe.new_doc("Role Profile")
	profile.role_profile = ROLE
	for role in PROFILE_ROLES:
		if frappe.db.exists("Role", role):
			profile.append("roles", {"role": role})
	profile.insert(ignore_permissions=True)


def create_module_profile():
	if frappe.db.exists("Module Profile", ROLE):
		return
	profile = frappe.new_doc("Module Profile")
	profile.module_profile_name = ROLE
	for module in BLOCKED_MODULES:
		if frappe.db.exists("Module Def", module):
			profile.append("block_modules", {"module": module})
	profile.insert(ignore_permissions=True)
