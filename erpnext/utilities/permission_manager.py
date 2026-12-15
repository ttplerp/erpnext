"""Report and page access for the Role Permissions Manager page.

Role Permissions Manager only covers DocTypes. These methods let the same page
show and change which roles can open a Report or a Page
(see erpnext/public/js/permission_manager.js).

They use the same records as Frappe's "Role Permission for Page and Report" tool:
- "standard" roles: the Has Role rows on the Report or Page itself;
- a Custom Role record (one per report/page), which changes them.

Frappe applies a Custom Role differently to the two, and this module follows it:
- Report: the Custom Role's roles REPLACE the report's own roles
  (Report.is_permitted). A Custom Role with no roles falls back to them.
- Page: the Custom Role's roles are ADDED to the page's own roles
  (Page.is_permitted), so a page's own roles cannot be removed. They are still
  saved into the Custom Role, because the desk sidebar (boot.get_allowed_pages)
  reads only the Custom Role once one exists.

A screen with no roles at all is open to every user, so saving an empty list
is refused. Resetting to standard roles is a separate, explicit action.
"""

from collections import defaultdict

import frappe
from frappe import _

SCREEN_TYPES = ("Report", "Page")


@frappe.whitelist()
def get_screens():
	"""Reports and pages to list next to DocTypes in the page's search box."""
	frappe.only_for("System Manager")

	reports = frappe.get_all(
		"Report", filters={"disabled": 0}, fields=["name", "ref_doctype"], order_by="name"
	)
	# system pages (e.g. this one) are left out, as in Frappe's own tool
	pages = frappe.get_all(
		"Page", filters={"system_page": ("!=", 1)}, fields=["name", "title"], order_by="title"
	)
	return {"reports": reports, "pages": pages}


@frappe.whitelist()
def get_screen_roles(screen_type, name):
	"""Roles that can open the report or page, and where they come from."""
	frappe.only_for("System Manager")
	validate_screen(screen_type, name)

	standard = get_standard_roles(screen_type, name)
	custom = get_custom_roles(screen_type, name)

	if screen_type == "Report":
		roles = custom or standard
	else:
		roles = set(standard) | set(custom)

	return {
		"screen_type": screen_type,
		"name": name,
		"roles": sorted(roles),
		"standard_roles": sorted(standard),
		"changed": bool(custom),
		"ref_doctype": frappe.db.get_value("Report", name, "ref_doctype")
		if screen_type == "Report"
		else None,
	}


@frappe.whitelist()
def get_role_screens(role):
	"""Reports and pages the role can open, for the page's role-only view."""
	frappe.only_for("System Manager")

	# load every role row once instead of querying per report/page
	standard = defaultdict(set)
	for row in frappe.get_all(
		"Has Role", filters={"parenttype": ("in", SCREEN_TYPES)}, fields=["parenttype", "parent", "role"]
	):
		standard[(row.parenttype, row.parent)].add(row.role)

	custom_role_owner = {
		row.name: ("Report", row.report) if row.report else ("Page", row.page)
		for row in frappe.get_all("Custom Role", fields=["name", "report", "page"])
	}
	custom = defaultdict(set)
	for row in frappe.get_all(
		"Has Role", filters={"parenttype": "Custom Role"}, fields=["parent", "role"]
	):
		if row.parent in custom_role_owner:
			custom[custom_role_owner[row.parent]].add(row.role)

	def can_open(key):
		if key[0] == "Report":
			return role in (custom[key] or standard[key])
		return role in (standard[key] | custom[key])

	screens = get_screens()
	return [
		{"screen_type": "Report", "name": r.name, "label": r.name}
		for r in screens["reports"]
		if can_open(("Report", r.name))
	] + [
		{"screen_type": "Page", "name": p.name, "label": p.title or p.name}
		for p in screens["pages"]
		if can_open(("Page", p.name))
	]


@frappe.whitelist()
def set_screen_roles(screen_type, name, roles):
	"""Save the roles that can open the report or page."""
	frappe.only_for("System Manager")
	validate_screen(screen_type, name)

	roles = set(frappe.parse_json(roles) if isinstance(roles, str) else roles or [])
	missing = [role for role in roles if not frappe.db.exists("Role", role)]
	if missing:
		frappe.throw(_("Role {0} does not exist").format(", ".join(missing)))

	standard = set(get_standard_roles(screen_type, name))
	if screen_type == "Page":
		roles |= standard

	if not roles:
		frappe.throw(
			_("Keep at least one role. With no roles, every user can open this {0}.").format(
				_(screen_type)
			)
		)

	if roles == standard:
		delete_custom_role(screen_type, name)
	else:
		field = screen_type.lower()
		custom_role_name = frappe.db.get_value("Custom Role", {field: name})
		if custom_role_name:
			doc = frappe.get_doc("Custom Role", custom_role_name)
		else:
			doc = frappe.new_doc("Custom Role")
			doc.set(field, name)
		doc.set("roles", [{"role": role} for role in sorted(roles)])
		doc.save(ignore_permissions=True)

	clear_role_cache()
	return get_screen_roles(screen_type, name)


@frappe.whitelist()
def reset_screen_roles(screen_type, name):
	"""Go back to the roles set on the report or page itself."""
	frappe.only_for("System Manager")
	validate_screen(screen_type, name)

	delete_custom_role(screen_type, name)
	clear_role_cache()
	return get_screen_roles(screen_type, name)


def validate_screen(screen_type, name):
	if screen_type not in SCREEN_TYPES:
		frappe.throw(_("Screen type must be Report or Page"))
	if not frappe.db.exists(screen_type, name):
		frappe.throw(_("{0} {1} not found").format(_(screen_type), name))


def get_standard_roles(screen_type, name):
	return frappe.get_all(
		"Has Role", filters={"parenttype": screen_type, "parent": name}, pluck="role"
	)


def get_custom_roles(screen_type, name):
	custom_role_name = frappe.db.get_value("Custom Role", {screen_type.lower(): name})
	if not custom_role_name:
		return []
	return frappe.get_all(
		"Has Role", filters={"parenttype": "Custom Role", "parent": custom_role_name}, pluck="role"
	)


def delete_custom_role(screen_type, name):
	custom_role_name = frappe.db.get_value("Custom Role", {screen_type.lower(): name})
	if custom_role_name:
		frappe.delete_doc("Custom Role", custom_role_name, ignore_permissions=True)


def clear_role_cache():
	# workspaces cache each user's allowed reports and pages
	# (frappe.boot.get_allowed_pages_or_reports with cache=True)
	frappe.cache().delete_keys("user:*:has_role:")
