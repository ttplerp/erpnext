# Add "Deployment Attendance" (the report of attendance the Gojays mark in the app) and "Deployment
# Settings" links to the Deployment Management card of the Desuup Management workspace. That
# workspace exists only in the database, so the links are added here rather than in a workspace
# file. Training and payment settings (Desuup Settings) stay in the Training And Skilling
# workspace. The approval workflow is shown on Deployment Settings' Workflow tab, so the card has no
# Workflow link (that list holds every workflow in the system).

import frappe

WORKSPACE = "Desuup Management"
CARD = "Deployment Management"
LINKS = [
	("Deployment Attendance", "Report", "Deployment Attendance"),
	("Deployment Settings", "DocType", "Deployment Settings"),
]
# targets an earlier version of this patch linked, removed again on a re-run
RETIRED = {("DocType", "Workflow")}
COPIED_FIELDS = ("type", "label", "link_type", "link_to", "is_query_report", "hidden", "onboard", "link_count",
	"dependencies", "only_for", "icon", "description")


def execute():
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	ws = frappe.get_doc("Workspace", WORKSPACE)
	rows = [{f: link.get(f) for f in COPIED_FIELDS} for link in sorted(ws.links, key=lambda link: link.idx)]

	card_at = next((i for i, r in enumerate(rows) if r["type"] == "Card Break" and r["label"] == CARD), None)
	if card_at is None:
		return
	# the card's links run until the next Card Break; drop ours from an earlier run, then add them last
	card_end = next((i for i in range(card_at + 1, len(rows)) if rows[i]["type"] == "Card Break"), len(rows))
	targets = {(link_type, link_to) for _, link_type, link_to in LINKS} | RETIRED
	card_links = [r for r in rows[card_at + 1 : card_end] if (r["link_type"], r["link_to"]) not in targets]
	new_links = [
		{"type": "Link", "label": label, "link_type": link_type, "link_to": link_to,
			"is_query_report": 1 if link_type == "Report" else 0, "hidden": 0, "onboard": 0, "link_count": 0}
		for label, link_type, link_to in LINKS
	]
	rows[card_at]["link_count"] = len(card_links) + len(new_links)
	rows = rows[: card_at + 1] + card_links + new_links + rows[card_end:]

	# cards are read from the links in idx order, so number them again from 1
	ws.set("links", [])
	for idx, row in enumerate(rows, start=1):
		ws.append("links", dict(row, idx=idx))
	ws.flags.ignore_permissions = True
	ws.save()
