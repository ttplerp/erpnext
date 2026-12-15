# Office attendance (an office's own members, not event deployments): add an "Office Attendance"
# card inside the existing Desuup Management workspace. That workspace exists only in the
# database, so the card is added here rather than in a workspace file. The Super Admin only
# assigns coordinators and reads reports; members are managed by coordinators in the mobile app.
# Links a user has no permission for are hidden by the desk, so only System Managers and Dzongkhag
# Coordinators see them.

import json

import frappe

WORKSPACE = "Desuup Management"
CARD = "Office Attendance"
LINKS = [
	# the office master: the Super Admin sets each office's Dzongkhag here
	("Office (Branch)", "DocType", "Branch"),
	("Coordinator Assignment", "DocType", "Office Coordinator Assignment"),
	("Office Attendance Summary", "Report", "Office Attendance Summary"),
	("Unmarked Offices", "Report", "Unmarked Offices"),
]
# targets an earlier version of this patch linked, removed again on a re-run
RETIRED = {("DocType", "Office Posting")}


def is_ours(link):
	# matched on the target, not the label, so a renamed or retired link replaces the old row
	if link.type == "Card Break":
		return link.label == CARD
	targets = {(link_type, link_to) for _, link_type, link_to in LINKS} | RETIRED
	return (link.link_type, link.link_to) in targets


def execute():
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	ws = frappe.get_doc("Workspace", WORKSPACE)

	# Cards are read from the links in idx order, and this workspace's idx values have gaps
	# (1-3, 16-17, 25-27, ...). Drop any rows from an earlier run and place the card's rows after
	# the highest existing idx, so they cannot interleave with another card's links.
	others = [link for link in ws.links if not is_ours(link)]
	next_idx = max((link.idx for link in others), default=0) + 1
	ws.set("links", others)

	ws.append(
		"links",
		{"idx": next_idx, "type": "Card Break", "label": CARD, "link_count": len(LINKS), "hidden": 0, "onboard": 0},
	)
	for offset, (label, link_type, link_to) in enumerate(LINKS, start=1):
		ws.append(
			"links",
			{
				"idx": next_idx + offset,
				"type": "Link",
				"label": label,
				"link_type": link_type,
				"link_to": link_to,
				"is_query_report": 1 if link_type == "Report" else 0,
				"hidden": 0,
				"onboard": 0,
				"link_count": 0,
			},
		)

	content = [
		block
		for block in json.loads(ws.content or "[]")
		if not (block.get("type") == "card" and block.get("data", {}).get("card_name") == CARD)
	]
	content.append({"type": "card", "data": {"card_name": CARD, "col": 4}})
	ws.content = json.dumps(content, separators=(",", ":"))
	ws.flags.ignore_permissions = True
	ws.save()
