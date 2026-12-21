# Add a "Pelsung Cohort" card (the cohort master and the report of who chose which cohort) to the
# Desuup Management workspace. That workspace exists only in the database, so the card is added here
# rather than in a workspace file.

import json

import frappe

WORKSPACE = "Desuup Management"
CARD = "Pelsung Cohort"
LINKS = [
	("Cohort Setup", "DocType", "Pelsung Cohort"),
	("Cohort Report", "Report", "Pelsung Cohort Report"),
]


def execute():
	if not frappe.db.exists("Workspace", WORKSPACE):
		return
	ws = frappe.get_doc("Workspace", WORKSPACE)
	if any(link.type == "Card Break" and link.label == CARD for link in ws.links):
		return

	# cards are read from the links in idx order, so this card's rows go after the highest idx
	next_idx = max((link.idx for link in ws.links), default=0) + 1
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

	content = json.loads(ws.content or "[]")
	if not any(b.get("type") == "card" and b.get("data", {}).get("card_name") == CARD for b in content):
		content.append({"type": "card", "data": {"card_name": CARD, "col": 4}})
	ws.content = json.dumps(content, separators=(",", ":"))
	ws.flags.ignore_permissions = True
	ws.save()
