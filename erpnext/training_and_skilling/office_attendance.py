# Copyright (c) 2026, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

"""Office attendance: daily attendance for Desuups stationed at an office.

This is not for event deployments (Desuup Deployment). The Super Admin assigns one coordinator
per office (Office Coordinator Assignment, keyed on the coordinator's DS number; no Frappe role).
In the mobile app the coordinator keeps the office's member list: they look a Desuup up by DS
number or CID and add them, and remove them when they leave (an Office Posting per membership,
read-only in the desk). A Desuup belongs to one office at a time, as a member or as a coordinator.
Every day the coordinator marks the members Present or Absent; their own day is marked Present
when they submit. Apart from the coordinator in the app, only the Super Admin (System Manager or DHQ Admin)
can add, cancel or amend Office attendance, from the desk; every other path is refused.

Each Present day creates one submitted Deployment Entry; the Deployment Entry's own on_submit
adds the heart point to Desuup.heart_points, so office points land in the same history and total
the Desuup already has. Cancelling the attendance cancels that entry, which takes the point back.

In the desk, the Coordinator Assignment list and the office reports are open to the Super Admin,
who sees every office and can filter by dzongkhag and office, and to the Dzongkhag Coordinator
role, which sees only the offices of its own dzongkhags: the dzongkhags in the user's User
Permissions on Dzongkhags, an office's dzongkhag being the one set on its Branch. Dzongkhag
Coordinators only view; the role's rights are ordinary role permissions (Role Permissions Manager).
"""

import hashlib
import os
import re
from urllib.parse import unquote, urlencode, urlparse

import frappe
from frappe import _
from frappe.core.doctype.user_permission.user_permission import get_user_permissions
from frappe.utils import add_days, formatdate, getdate, get_url, today

OFFICE = "Office"
OFFICE_STATUSES = ("Present", "Absent")
HEART_POINTS_PER_DAY = 1
EDIT_WINDOW_DAYS = 3
# Super Admin: sees every office and corrects office attendance in the desk. DHQ Admin is the
# De-suung HQ administrator (no System Manager, limited to company De-suung HQ).
SUPER_ADMIN_ROLES = ("System Manager", "DHQ Admin")
DZONGKHAG_COORDINATOR_ROLE = "Dzongkhag Coordinator"
# the app loads member photos from this endpoint (desuup_app_api.get_office_member_photo)
MEMBER_PHOTO_URL = "/api/method/erpnext.desuup_app_api.get_office_member_photo"
PHOTO_TYPES = {".jpg", ".jpeg", ".png", ".webp"}
IMG_SRC = re.compile(r"""src\s*=\s*["']([^"']+)["']""", re.IGNORECASE)
# after find_desuup shows a Desuup, the coordinator may load their photo for this long
FOUND_PHOTO_SECONDS = 60 * 60


def earliest_editable_date():
	return getdate(add_days(today(), -EDIT_WINDOW_DAYS))


def is_super_admin(user=None):
	return bool(set(SUPER_ADMIN_ROLES) & set(frappe.get_roles(user)))


def get_session_desuup():
	"""The Desuup behind the logged-in mobile app user (app logins use the CID as the user id)."""
	return frappe.db.get_value("Desuup", {"cid_number": frappe.session.user}, "name")


def get_posting_status(from_date, to_date, on_date=None):
	on_date = getdate(on_date or today())
	if getdate(from_date) > on_date:
		return "Upcoming"
	if to_date and getdate(to_date) < on_date:
		return "Ended"
	return "Active"


def get_active_assignment(desuup, on_date=None):
	"""The Office Coordinator Assignment giving this Desuup attendance rights on the date, if any."""
	if not desuup:
		return None
	rows = frappe.db.sql(
		"""
		select name, branch, from_date, to_date
		from `tabOffice Coordinator Assignment`
		where desuup = %(desuup)s and active = 1
			and from_date <= %(on_date)s
			and (to_date is null or to_date >= %(on_date)s)
		order by from_date desc
		limit 1
		""",
		{"desuup": desuup, "on_date": getdate(on_date or today())},
		as_dict=True,
	)
	return rows[0] if rows else None


def get_office_posting(desuup, branch, on_date):
	"""Name of the Office Posting stationing the Desuup at this office on the date, if any."""
	rows = frappe.db.sql(
		"""
		select name from `tabOffice Posting`
		where desuup = %(desuup)s and branch = %(branch)s
			and from_date <= %(on_date)s
			and (to_date is null or to_date >= %(on_date)s)
		limit 1
		""",
		{"desuup": desuup, "branch": branch, "on_date": getdate(on_date)},
	)
	return rows[0][0] if rows else None


def get_live_memberships(desuup):
	"""The Desuup's memberships that have not ended yet (current, or starting later), any office."""
	return frappe.db.sql(
		"""
		select name, branch, from_date, to_date from `tabOffice Posting`
		where desuup = %(desuup)s and (to_date is null or to_date >= %(today)s)
		order by from_date
		""",
		{"desuup": desuup, "today": today()},
		as_dict=True,
	)


def get_office_coordinator_name(branch):
	rows = frappe.db.sql(
		"""
		select desuup_name from `tabOffice Coordinator Assignment`
		where branch = %(branch)s and active = 1
			and from_date <= %(today)s and (to_date is null or to_date >= %(today)s)
		order by from_date desc
		limit 1
		""",
		{"branch": branch, "today": today()},
	)
	return rows[0][0] if rows else None


def end_membership(posting, end_date):
	"""Close a membership on end_date, or on its last attended day if that is later. A membership
	that would end before it started (added by mistake) is deleted instead."""
	doc = frappe.get_doc("Office Posting", posting)
	last_day = frappe.db.sql(
		"""
		select max(attendance_date) from `tabDesuup Attendance`
		where reference_doctype = 'Office Posting' and reference_name = %(name)s and docstatus = 1
		""",
		{"name": posting},
	)[0][0]
	end_date = getdate(end_date)
	if last_day and getdate(last_day) > end_date:
		end_date = getdate(last_day)
	if end_date < getdate(doc.from_date):
		# force skips Frappe's link checks: they scan every table with a Dynamic Link (~20s per
		# request). OfficePosting.on_trash, which still runs, checks the one doctype that links here.
		frappe.delete_doc("Office Posting", posting, ignore_permissions=True, force=True)
		return None
	doc.to_date = end_date
	doc.flags.via_office_app = True
	doc.flags.ignore_permissions = True
	doc.save()
	return doc


def get_stationed_desuups(branch, on_date, exclude=None):
	"""Desuups that Office Posting records station at this office on the date."""
	return frappe.db.sql(
		"""
		select op.name as office_posting, op.desuup, d.desuup_name, d.cid_number as cid, d.gender
		from `tabOffice Posting` op
		inner join `tabDesuup` d on d.name = op.desuup
		where op.branch = %(branch)s
			and op.from_date <= %(on_date)s
			and (op.to_date is null or op.to_date >= %(on_date)s)
			and op.desuup != %(exclude)s
		order by d.desuup_name
		""",
		{"branch": branch, "on_date": getdate(on_date), "exclude": exclude or ""},
		as_dict=True,
	)


def get_marked_attendance(desuups, attendance_date):
	if not desuups:
		return {}
	return {
		row.desuup: row
		for row in frappe.get_all(
			"Desuup Attendance",
			filters={"attendance_date": attendance_date, "docstatus": 1, "desuup": ("in", desuups)},
			fields=["name", "desuup", "status", "attendance_for", "branch"],
		)
	}


# Coordinator actions, called from the mobile API with the Desuup of the logged-in user.


def check_coordinator(coordinator, attendance_date):
	"""Return the caller's assignment. The office always comes from the assignment, never from the app."""
	if not coordinator:
		frappe.throw(_("No Desuup is linked to this login"), frappe.PermissionError)
	assignment = get_active_assignment(coordinator)
	if not assignment:
		frappe.throw(_("You are not assigned as an office coordinator"), frappe.PermissionError)
	if not attendance_date:
		frappe.throw(_("Date is required"))

	attendance_date = getdate(attendance_date)
	if attendance_date > getdate(today()):
		frappe.throw(_("Attendance cannot be marked for a future date"))
	if attendance_date < earliest_editable_date():
		frappe.throw(
			_("Attendance can only be marked or changed for the last {0} days").format(EDIT_WINDOW_DAYS)
		)
	if attendance_date < getdate(assignment.from_date):
		frappe.throw(
			_("Your coordinator assignment starts on {0}").format(formatdate(assignment.from_date))
		)
	return assignment


def get_coordinator_office(coordinator):
	assignment = get_active_assignment(coordinator)
	if not assignment:
		return None
	return frappe._dict(
		assignment=assignment.name,
		branch=assignment.branch,
		from_date=assignment.from_date,
		to_date=assignment.to_date,
		earliest_date=max(getdate(assignment.from_date), earliest_editable_date()),
		latest_date=getdate(today()),
	)


def get_office_desuups(coordinator, attendance_date):
	assignment = check_coordinator(coordinator, attendance_date)
	attendance_date = getdate(attendance_date)
	desuups = get_stationed_desuups(assignment.branch, attendance_date, exclude=coordinator)
	marked = get_marked_attendance([d.desuup for d in desuups] + [coordinator], attendance_date)

	for d in desuups:
		att = marked.get(d.desuup)
		d.attendance_name = att.name if att else None
		d.attendance_status = att.status if att else None
		# a day already marked by another process (e.g. a training) cannot be changed from here
		d.editable = not att or (att.attendance_for == OFFICE and att.branch == assignment.branch)

	# added already but joining on a later day (they were leaving another office): shown, not markable yet
	upcoming = frappe.db.sql(
		"""
		select op.desuup, d.desuup_name, op.from_date as joins_on
		from `tabOffice Posting` op
		inner join `tabDesuup` d on d.name = op.desuup
		where op.branch = %(branch)s and op.from_date > %(on_date)s
			and (op.to_date is null or op.to_date >= op.from_date)
		order by op.from_date, d.desuup_name
		""",
		{"branch": assignment.branch, "on_date": attendance_date},
		as_dict=True,
	)

	# one query for the whole list; Desuups without a photo on this site get None
	photo_links = get_member_photo_links([row.desuup for row in desuups + upcoming])
	for row in desuups + upcoming:
		row.photo = photo_links.get(row.desuup)

	own = marked.get(coordinator)
	return frappe._dict(
		branch=assignment.branch,
		date=attendance_date,
		desuups=desuups,
		upcoming=upcoming,
		# the coordinator is not in the list: their own day is marked Present when they submit
		coordinator=frappe._dict(
			desuup=coordinator,
			attendance_name=own.name if own else None,
			attendance_status=own.status if own else None,
		),
	)


# Member photos. The app gets a link per member from get_office_desuups and loads it with its token;
# the photo is sent only to the coordinator of an office the member belongs to.


def photo_file_url(value):
	"""The File url in a Desuup's photo field, or None. The field can hold a path
	(/private/files/x.jpg), a full URL on this site, or an <img src="..."> tag. Only image files
	on this site count."""
	value = (value or "").strip()
	match = IMG_SRC.search(value)
	if match:
		value = match.group(1)
	parsed = urlparse(value)
	if parsed.netloc and parsed.netloc != urlparse(get_url()).netloc:
		return None
	path = unquote(parsed.path)
	if not path.startswith(("/files/", "/private/files/")) or ".." in path.split("/"):
		return None
	if os.path.splitext(path)[1].lower() not in PHOTO_TYPES:
		return None
	return path


def member_photo_link(desuup, file_url):
	"""The link the app loads the photo from, or None when there is no photo."""
	if not file_url:
		return None
	return MEMBER_PHOTO_URL + "?" + urlencode(
		# v changes when the photo changes, so the app does not show an old cached one
		{"desuup": desuup, "v": hashlib.sha1(file_url.encode()).hexdigest()[:10]}
	)


def get_member_photo_links(desuups):
	"""{desuup: photo link} for a list, in one query. Desuups without a photo here are left out."""
	if not desuups:
		return {}
	rows = frappe.get_all("Desuup", filters={"name": ("in", list(set(desuups)))}, fields=["name", "photo"])
	return {row.name: member_photo_link(row.name, photo_file_url(row.photo)) for row in rows}


def found_photo_key(desuup):
	# per login, so only the coordinator who looked the Desuup up may load the photo
	return f"office_found_photo:{frappe.session.user}:{desuup}"


def allow_found_photo(desuup):
	frappe.cache().set_value(found_photo_key(desuup), 1, expires_in_sec=FOUND_PHOTO_SECONDS)


def found_photo_allowed(desuup):
	# expires=True reads Redis every time: an expiring key is never copied into the request's local cache
	return bool(frappe.cache().get_value(found_photo_key(desuup), expires=True))


def send_member_photo(coordinator, desuup):
	"""Send a Desuup's photo to the coordinator of an office they belong to (current, upcoming or
	past membership, so past attendance shows photos too), or who looked them up with find_desuup in
	the last hour. Anyone who is not a coordinator gets 403; any other Desuup gets the same 404 as
	one with no photo, so nothing is revealed. Only the image on the Desuup's own record can be
	sent, never another file."""
	assignment = check_coordinator(coordinator, today())
	is_member = desuup and frappe.db.exists("Office Posting", {"desuup": desuup, "branch": assignment.branch})
	if not is_member and not (desuup and found_photo_allowed(desuup)):
		raise frappe.DoesNotExistError(_("No photo"))

	file_url = photo_file_url(frappe.db.get_value("Desuup", desuup, "photo"))
	file_name = file_url and frappe.db.get_value("File", {"file_url": file_url}, "name")
	if not file_name:
		raise frappe.DoesNotExistError(_("No photo"))
	path = frappe.get_doc("File", file_name).get_full_path()
	if not os.path.isfile(path):
		raise frappe.DoesNotExistError(_("No photo"))

	with open(path, "rb") as f:
		frappe.local.response.filecontent = f.read()
	frappe.local.response.filename = "photo" + os.path.splitext(file_url)[1].lower()
	# an attachment, so a browser never renders it on the ERP domain
	frappe.local.response.type = "download"


# Member list, kept by the coordinator in the app


def find_desuup(coordinator, query):
	"""Look a Desuup up by exact DS number or CID, for the coordinator's Add screen."""
	assignment = check_coordinator(coordinator, today())
	# spaces typed by mistake are dropped; matching ignores upper/lower case
	query = "".join((query or "").split())
	if not query:
		frappe.throw(_("Enter a DS number or CID"), title=_("Details Required"))

	# a CID is digits only; every DS number has letters, e.g. DS(65)26-1065
	is_cid = query.isdigit()
	fields = ["name", "desuup_name", "cid_number", "gender", "status", "batch_number", "dzongkhag", "photo"]
	desuup = frappe.db.get_value(
		"Desuup", {"cid_number": query} if is_cid else {"name": query}, fields, as_dict=True
	)
	if not desuup:
		if is_cid:
			frappe.throw(
				_("No Desuup found with CID {0}. Check the CID and try again.").format(query),
				title=_("Desuup Not Found"),
			)
		frappe.throw(
			_("No Desuup found with DS number {0}. Check the DS number, including the brackets and dash, and try again.").format(
				query
			),
			title=_("Desuup Not Found"),
		)

	check = get_add_check(desuup.name, assignment.branch, coordinator)
	if check.elsewhere:
		# active in another office: the lookup itself is refused, with who has to act
		frappe.throw(check.elsewhere, title=_("Active in Another Office"))

	# shown to this coordinator now, so they may load the photo for a while even before adding them
	photo_url = photo_file_url(desuup.photo)
	if photo_url:
		allow_found_photo(desuup.name)
	return frappe._dict(
		desuup=desuup.name,
		desuup_name=desuup.desuup_name,
		cid=desuup.cid_number,
		gender=desuup.gender,
		status=desuup.status,
		batch=desuup.batch_number,
		dzongkhag=desuup.dzongkhag,
		photo=member_photo_link(desuup.name, photo_url),
		can_add=not check.reason,
		reason=check.reason,
		joins_on=check.joins_on,
	)


def get_add_check(desuup, branch, coordinator):
	"""Can the coordinator of `branch` add this Desuup, and from which day? A Desuup is active in one
	office at a time, as a member or as a coordinator. Returns:
	- elsewhere: message when they are active in another office (blocks the lookup and the add)
	- reason: message when they cannot be added for another reason (blocks the add)
	- joins_on: the day they would join; later than today when another office has removed them
	  but they stay on its list until the end of a day already marked there"""
	info = frappe.db.get_value("Desuup", desuup, ["desuup_name", "status"], as_dict=True)
	label = f"{info.desuup_name} ({desuup})"
	check = frappe._dict(elsewhere=None, reason=None, joins_on=getdate(today()))

	if desuup == coordinator:
		check.reason = _("You are this office's coordinator, so your own attendance is marked automatically")
		return check

	coordinating = get_active_assignment(desuup)
	if coordinating and coordinating.branch != branch:
		check.elsewhere = _(
			"{0} is the coordinator of {1}, so they cannot be added to another office. Ask the Super Admin to end that assignment first."
		).format(label, coordinating.branch)
		return check

	for membership in get_live_memberships(desuup):
		if membership.branch == branch:
			if not membership.to_date:
				check.reason = _("{0} is already a member of your office").format(label)
			# otherwise they were removed from this office: adding them again reopens it
			continue
		if not membership.to_date:
			office_coordinator = get_office_coordinator_name(membership.branch)
			if office_coordinator:
				check.elsewhere = _(
					"{0} is currently active in {1}. Ask {1}'s coordinator, {2}, to remove them from that office first."
				).format(label, membership.branch, office_coordinator)
			else:
				check.elsewhere = _(
					"{0} is currently active in {1}, which has no coordinator at present. Ask the Super Admin to remove them from that office first."
				).format(label, membership.branch)
			return check
		# removed from that office, on its list until to_date: they can join here the day after
		check.joins_on = max(check.joins_on, getdate(add_days(membership.to_date, 1)))

	if not check.reason and info.status == "Expired":
		check.reason = _("{0} has status Expired, so they cannot be added").format(label)
	return check


def add_office_member(coordinator, desuup):
	assignment = check_coordinator(coordinator, today())
	if not desuup or not frappe.db.exists("Desuup", desuup):
		frappe.throw(_("Desuup {0} not found").format(desuup))
	check = get_add_check(desuup, assignment.branch, coordinator)
	if check.elsewhere or check.reason:
		frappe.throw(check.elsewhere or check.reason, title=_("Cannot Add"))

	# removed from this office by mistake earlier: reopen that membership rather than start a second one
	reopened = None
	if check.joins_on == getdate(today()):
		reopened = frappe.db.get_value(
			"Office Posting",
			{"desuup": desuup, "branch": assignment.branch, "to_date": (">=", add_days(today(), -1))},
			"name",
		)
	if reopened:
		posting = frappe.get_doc("Office Posting", reopened)
		posting.to_date = None
		posting.removed_by = None
	else:
		posting = frappe.get_doc(
			{
				"doctype": "Office Posting",
				"desuup": desuup,
				"branch": assignment.branch,
				"from_date": check.joins_on,
				"added_by": coordinator,
			}
		)
	posting.flags.via_office_app = True
	posting.flags.ignore_permissions = True
	posting.save()
	return frappe._dict(desuup=desuup, desuup_name=posting.desuup_name, branch=posting.branch, from_date=posting.from_date)


def remove_office_member(coordinator, desuup):
	"""The member left the office: they drop off the list from today, or from tomorrow if today is
	already marked for them. Their past attendance and heart points stay."""
	assignment = check_coordinator(coordinator, today())
	# a current member, or one added to join on a later day (that membership is simply deleted)
	posting = get_office_posting(desuup, assignment.branch, today()) or frappe.db.get_value(
		"Office Posting",
		{"desuup": desuup, "branch": assignment.branch, "from_date": (">", today()), "to_date": ("is", "not set")},
		"name",
	)
	if not posting:
		frappe.throw(_("{0} is not a member of {1}").format(desuup, assignment.branch))
	frappe.db.set_value("Office Posting", posting, "removed_by", coordinator, update_modified=False)
	ended = end_membership(posting, add_days(today(), -1))
	return frappe._dict(desuup=desuup, branch=assignment.branch, last_day=ended.to_date if ended else None)


def submit_office_attendance(coordinator, attendance_date, attendance_detail):
	assignment = check_coordinator(coordinator, attendance_date)
	attendance_date = getdate(attendance_date)

	rows = frappe.parse_json(attendance_detail) if isinstance(attendance_detail, str) else attendance_detail
	if not isinstance(rows, list):
		frappe.throw(_("Attendance details are required"))
	if any(not isinstance(row, dict) for row in rows):
		frappe.throw(_("Invalid attendance details"))
	# the coordinator's own day is handled below, whatever the app sent for it
	rows = [row for row in rows if row.get("desuup") != coordinator]

	# check every row before saving any, so one bad row does not leave half a day marked
	stationed = {d.desuup for d in get_stationed_desuups(assignment.branch, attendance_date, exclude=coordinator)}
	seen = set()
	for row in rows:
		desuup, status = row.get("desuup"), row.get("status")
		if desuup not in stationed:
			frappe.throw(
				_("{0} is not a member of {1} on {2}").format(
					desuup, assignment.branch, formatdate(attendance_date)
				)
			)
		if status not in OFFICE_STATUSES:
			frappe.throw(_("Status for {0} must be Present or Absent").format(desuup))
		if desuup in seen:
			frappe.throw(_("{0} appears more than once").format(desuup))
		seen.add(desuup)

	results = [
		save_office_attendance(row["desuup"], row["status"], attendance_date, assignment.branch, coordinator)
		for row in rows
	]
	return frappe._dict(
		branch=assignment.branch,
		date=attendance_date,
		results=results,
		coordinator=mark_coordinator_present(coordinator, attendance_date, assignment.branch),
	)


def mark_coordinator_present(coordinator, attendance_date, branch):
	"""The coordinator is at the office when they take attendance, so their own day is marked
	Present the first time they submit for that date. An existing record for the day (for example a
	Super Admin correction) is left as it is."""
	existing = frappe.db.get_value(
		"Desuup Attendance",
		{"desuup": coordinator, "attendance_date": attendance_date, "docstatus": 1},
		["name", "status"],
		as_dict=True,
	)
	if existing:
		return frappe._dict(desuup=coordinator, status=existing.status, attendance=existing.name, action="unchanged")
	return save_office_attendance(coordinator, "Present", attendance_date, branch, coordinator)


def save_office_attendance(desuup, status, attendance_date, branch, coordinator):
	"""Create the day's record. A changed status cancels the old record, which reverses its heart
	point, and amends it with the new status."""
	existing = frappe.db.get_value(
		"Desuup Attendance",
		{"desuup": desuup, "attendance_date": attendance_date, "docstatus": 1},
		["name", "status", "attendance_for", "branch"],
		as_dict=True,
	)
	if existing:
		if existing.attendance_for != OFFICE or existing.branch != branch:
			frappe.throw(
				_("{0} already has attendance on {1} from another record: {2}").format(
					desuup, formatdate(attendance_date), existing.name
				)
			)
		if existing.status == status:
			return frappe._dict(desuup=desuup, status=status, attendance=existing.name, action="unchanged")
		old = frappe.get_doc("Desuup Attendance", existing.name)
		old.flags.ignore_permissions = True
		old.flags.via_office_app = True
		old.cancel()

	attendance = frappe.get_doc(
		{
			"doctype": "Desuup Attendance",
			"desuup": desuup,
			"attendance_date": attendance_date,
			"attendance_for": OFFICE,
			"status": status,
			"branch": branch,
			"marked_by": coordinator,
			"company": frappe.db.get_value("Desuup", desuup, "company")
			or frappe.db.get_value("Branch", branch, "company"),
			"amended_from": existing.name if existing else None,
		}
	)
	attendance.flags.ignore_permissions = True
	attendance.flags.via_office_app = True
	attendance.insert()
	attendance.submit()
	return frappe._dict(
		desuup=desuup,
		status=status,
		attendance=attendance.name,
		action="changed" if existing else "created",
	)


# Desuup Attendance hooks. They run only for attendance_for == "Office".


def check_office_access(doc):
	"""Office attendance earns heart points, so it may come only from the coordinator through the
	mobile API, or from the Super Admin in the desk. (`flags` cannot be set from a request payload;
	Frappe treats it as a reserved key.)"""
	if doc.flags.via_office_app or is_super_admin():
		return
	frappe.throw(
		_("Office attendance is taken by the office's coordinator in the mobile app, or corrected by the Super Admin"),
		frappe.PermissionError,
	)


def validate_office_attendance(doc):
	check_office_access(doc)
	if doc.status not in OFFICE_STATUSES:
		frappe.throw(_("Office attendance can only be Present or Absent"))
	if not doc.branch:
		frappe.throw(_("Branch is mandatory for Office attendance"))

	if doc.flags.via_office_app:
		# the logged-in Desuup (by DS number) must be this office's coordinator, whatever the app sent
		coordinator = get_session_desuup()
		assignment = get_active_assignment(coordinator)
		if not assignment or assignment.branch != doc.branch or doc.marked_by != coordinator:
			frappe.throw(_("Only the office's coordinator can mark Office attendance"), frappe.PermissionError)
		if getdate(doc.attendance_date) < earliest_editable_date():
			frappe.throw(
				_("Attendance can only be marked or changed for the last {0} days").format(EDIT_WINDOW_DAYS)
			)
	else:
		# Super Admin in the desk: no date window, and the record shows no coordinator marked it
		doc.marked_by = None

	# a member of this office that day, or the office's own coordinator that day
	posting = get_office_posting(doc.desuup, doc.branch, doc.attendance_date)
	if posting:
		doc.reference_doctype, doc.reference_name = "Office Posting", posting
		return
	assignment = get_active_assignment(doc.desuup, doc.attendance_date)
	if assignment and assignment.branch == doc.branch:
		doc.reference_doctype, doc.reference_name = "Office Coordinator Assignment", assignment.name
		return
	frappe.throw(
		_("{0} is not a member of {1} on {2}").format(doc.desuup, doc.branch, formatdate(doc.attendance_date))
	)


def add_heart_point(doc):
	"""One submitted Deployment Entry per Present day; its on_submit adds the point to Desuup.heart_points."""
	if doc.status != "Present":
		return
	if frappe.db.exists("Deployment Entry", {"desuup_attendance": doc.name, "docstatus": 1}):
		return

	entry = frappe.get_doc(
		{
			"doctype": "Deployment Entry",
			"desuup": doc.desuup,
			"type_of_deployment": OFFICE,
			"branch": doc.branch,
			"attendance_date": doc.attendance_date,
			"desuup_attendance": doc.name,
			"start_date": doc.attendance_date,
			"end_date": doc.attendance_date,
			"days_attended": 1,
			"heart_points": HEART_POINTS_PER_DAY,
			"code": doc.branch,
			"description": f"Office Attendance - {doc.branch}",
		}
	)
	entry.flags.ignore_permissions = True
	entry.insert()
	entry.submit()


def remove_heart_point(doc):
	"""Cancel the day's Deployment Entry; its on_cancel takes the point back off Desuup.heart_points."""
	for name in frappe.get_all(
		"Deployment Entry", filters={"desuup_attendance": doc.name, "docstatus": 1}, pluck="name"
	):
		entry = frappe.get_doc("Deployment Entry", name)
		entry.flags.ignore_permissions = True
		# nothing can block this cancel: the only link to a Deployment Entry is its own amendment, which
		# cannot be submitted while this entry is. Skipping Frappe's back-link check avoids an unindexed
		# scan of the whole Deployment Entry table and a rebuild of the system-wide Dynamic Link map.
		entry.flags.ignore_links = True
		entry.cancel()


# Desk screens: which offices a user may see


def get_user_dzongkhags(user=None):
	"""None for the Super Admin (every office). Anyone else gets the dzongkhags of their User
	Permissions on Dzongkhags, which is empty when none have been given."""
	user = user or frappe.session.user
	if is_super_admin(user):
		return None
	return sorted({perm.get("doc") for perm in get_user_permissions(user).get("Dzongkhags", [])})


def get_scope_dzongkhags(dzongkhag=None):
	"""Dzongkhags an office screen shows for the session user: None means every office. A Dzongkhag
	filter narrows it; one outside the user's own dzongkhags leaves nothing."""
	allowed = get_user_dzongkhags()
	if allowed == []:
		frappe.throw(
			_("No dzongkhag is assigned to you. Ask the Super Admin to add a User Permission for Dzongkhags."),
			frappe.PermissionError,
			title=_("No Dzongkhag"),
		)
	if dzongkhag:
		return [dzongkhag] if allowed is None or dzongkhag in allowed else []
	return allowed


def office_scope_condition(filters, branch_column):
	"""SQL condition (" and ...") limiting a report to the offices the user may see and the Dzongkhag
	and Office filters ask for. Adds the values it uses to filters."""
	conditions = ""
	if filters.get("branch"):
		conditions += f" and {branch_column} = %(branch)s"
	dzongkhags = get_scope_dzongkhags(filters.get("dzongkhag"))
	if dzongkhags is not None:
		if not dzongkhags:
			return " and 1 = 0"
		filters["scope_dzongkhags"] = dzongkhags
		conditions += f" and {branch_column} in (select name from `tabBranch` where dzongkhag in %(scope_dzongkhags)s)"
	return conditions


def viewer_columns(columns):
	"""Report columns for the session user. Frappe re-filters every report's rows by the viewer's own
	permissions on each Link column's doctype. A Dzongkhag Coordinator has none on Branch or Desuup, so
	the report would be refused, and Desuup's home-dzongkhag fields would drop members from other
	dzongkhags. Rows are already limited to their offices, so for anyone but the Super Admin the links
	are shown as plain text (records they could not open anyway)."""
	if is_super_admin():
		return columns
	for column in columns:
		if column.get("fieldtype") == "Link":
			column["fieldtype"] = "Data"
			column.pop("options", None)
	return columns


def get_assignment_query_conditions(user=None):
	"""permission_query_conditions for Office Coordinator Assignment."""
	dzongkhags = get_user_dzongkhags(user)
	if dzongkhags is None:
		return ""
	if not dzongkhags:
		return "1 = 0"
	values = ", ".join(frappe.db.escape(d) for d in dzongkhags)
	return f"`tabOffice Coordinator Assignment`.branch in (select name from `tabBranch` where dzongkhag in ({values}))"


def has_assignment_permission(doc, ptype=None, user=None):
	"""has_permission for Office Coordinator Assignment: False hides another dzongkhag's office;
	None leaves the decision to the role permissions."""
	dzongkhags = get_user_dzongkhags(user)
	if dzongkhags is None:
		return None
	if frappe.db.get_value("Branch", doc.branch, "dzongkhag") not in dzongkhags:
		return False
	return None


def update_office_dzongkhag(doc, method=None):
	"""Branch on_update: keep the Dzongkhag shown on its Coordinator Assignments in step with the
	office's (access itself always reads the Branch)."""
	frappe.db.sql(
		"""
		update `tabOffice Coordinator Assignment` set dzongkhag = %(dzongkhag)s
		where branch = %(branch)s and ifnull(dzongkhag, '') != ifnull(%(dzongkhag)s, '')
		""",
		{"branch": doc.name, "dzongkhag": doc.get("dzongkhag")},
	)


# Search for the Dzongkhag, Office and Desuup filters. Custom queries, so a Dzongkhag Coordinator
# needs no permission on Dzongkhags, Branch or Desuup and is offered only their own offices.


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def dzongkhag_query(doctype, txt, searchfield, start, page_len, filters):
	allowed = get_user_dzongkhags()
	if allowed == []:
		return []
	return frappe.db.sql(
		f"""
		select name from `tabDzongkhags`
		where ifnull(disabled, 0) = 0 and name like %(txt)s
			{"and name in %(allowed)s" if allowed else ""}
		order by name
		limit %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "allowed": allowed, "start": start, "page_len": page_len},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def office_query(doctype, txt, searchfield, start, page_len, filters):
	dzongkhags = get_scope_dzongkhags((filters or {}).get("dzongkhag"))
	if dzongkhags == []:
		return []
	return frappe.db.sql(
		f"""
		select name, dzongkhag from `tabBranch`
		where ifnull(disabled, 0) = 0 and name like %(txt)s
			{"and dzongkhag in %(dzongkhags)s" if dzongkhags else ""}
		order by name
		limit %(start)s, %(page_len)s
		""",
		{"txt": f"%{txt}%", "dzongkhags": dzongkhags, "start": start, "page_len": page_len},
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def office_desuup_query(doctype, txt, searchfield, start, page_len, filters):
	"""Desuups who are or were members or coordinators of the offices in scope."""
	filters = frappe._dict(filters or {})
	scope = office_scope_condition(filters, "x.branch")
	return frappe.db.sql(
		f"""
		select d.name, d.desuup_name
		from `tabDesuup` d
		inner join (
			select desuup, branch from `tabOffice Posting`
			union
			select desuup, branch from `tabOffice Coordinator Assignment`
		) x on x.desuup = d.name
		where (d.name like %(txt)s or d.desuup_name like %(txt)s) {scope}
		group by d.name
		order by d.desuup_name
		limit %(start)s, %(page_len)s
		""",
		dict(filters, txt=f"%{txt}%", start=start, page_len=page_len),
	)


# Scheduler


def expire_office_records():
	"""Daily: switch off coordinator assignments past their To Date and refresh Office Posting status.
	Access already stops on the To Date because every API call checks the dates; this keeps the
	Active flag and the list views accurate."""
	frappe.db.sql(
		"""
		update `tabOffice Coordinator Assignment`
		set active = 0
		where active = 1 and to_date is not null and to_date < %(today)s
		""",
		{"today": today()},
	)
	frappe.db.sql(
		"""
		update `tabOffice Posting`
		set status = case
			when from_date > %(today)s then 'Upcoming'
			when to_date is not null and to_date < %(today)s then 'Ended'
			else 'Active'
		end
		""",
		{"today": today()},
	)
