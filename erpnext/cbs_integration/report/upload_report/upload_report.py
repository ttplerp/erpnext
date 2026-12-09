# Copyright (c) 2024, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.t

from __future__ import unicode_literals
import frappe
from frappe import _
from erpnext.cbs_integration.doctype.cbs import get_data
from frappe.utils import getdate
import json

def execute(filters=None):
	columns = get_columns(filters)
	data = get_report_data(filters)
	return columns, data

def get_report_data(filters):
	res, data = [], []

	if filters.get('cbs_entry'):
		if filters.get('voucher_type') and filters.get('voucher_no'):
			res = frappe.db.get_all('CBS Entry Upload', {'cbs_entry': filters.get('cbs_entry'), 'voucher_type': filters.get('voucher_type'), 'voucher_no': filters.get('voucher_no')}, ['*'])
			#frappe.throw("hi")
		else:
			res = frappe.db.get_all('CBS Entry Upload', {'cbs_entry': filters.get('cbs_entry')}, ['*'])
			#frappe.throw('hi1')
	else:
		if filters.get('voucher_type') and filters.get('voucher_no') and frappe.db.exists('CBS Entry Upload', {'voucher_type': filters.get('voucher_type'), 'voucher_no': filters.get('voucher_no')}):
			res = frappe.db.get_all('CBS Entry Upload', {'voucher_type': filters.get('voucher_type'), 'voucher_no': filters.get('voucher_no')}, ['*'])
			#frappe.throw("hi2")
		else:
			res = get_data(doctype=filters.get("voucher_type"), docname=filters.get("voucher_no"), from_date=filters.get("from_date"), to_date=filters.get("to_date"))
			
	if filters.get('show_errors') and res:
		for i in res:
			row = frappe._dict(i)
			if row.error:
				data.append(row)
	else:
		data = res
	return data

def get_columns(filters):
	columns = [
		{
			"fieldname": "voucher_type",
			"label": _("Voucher Type"),
			"fieldtype": "Data",
			# "options": "DocType",
			"width": 100
		},
		{
			"fieldname": "voucher_no",
			"label": _("Voucher No"),
			"fieldtype": "Dynamic Link",
			"options": "voucher_type",
			"width": 100
		},
		{
			"fieldname": "journal_entry_type",
			"label": _("Journal Entry Type"),
			"fieldtype": "Data",
			"width": 100
		},
		{
			"fieldname": "account",
			"label": _("Account"),
			"fieldtype": "Link",
			"options": "Account",
			"width": 280
		},
		{
			"fieldname": "debit",
			"label": _("Debit"),
			"fieldtype": "Currency",
			"width": 120
		}, 
		{
			"fieldname": "credit",
			"label": _("Credit"),
			"fieldtype": "Currency",
			"width": 120
		},
		{
			"fieldname": "remarks",
			"label": _("Remarks"),
			"fieldtype": "Data",
			"width": 250
		},
		{
			"fieldname": "cbs_entry",
			"label": _("CBS Entry"),
			"fieldtype": "Link",
			"options": "CBS Entry",
			"width": 140
		},
		{
			"fieldname": "gl_type",
			"label": _("GL Type"),
			"fieldtype": "Data",
			"width": 110
		},
		{
			"fieldname": "branch_code",
			"label": _("Initiating Branch"),
			"fieldtype": "Data",
			"width": 60
		},
		{
			"fieldname": "account_number",
			"label": _("GL Code"),
			"fieldtype": "Data",
			"width": 120
		}, 
		{
			"fieldname": "amount",
			"label": _("Amount"),
			"fieldtype": "Currency",
			"width": 120
		},  
		{
			"fieldname": "processing_branch",
			"label": _("Processing Branch"),
			"fieldtype": "Data",
			"width": 80
		},
		{
			"fieldname": "posting_date",
			"label": _("Posting Date"),
			"fieldtype": "Data",
			"width": 100
		},
		{
			"fieldname": "gl_entry",
			"label": _("GL Entry"),
			"fieldtype": "Link",
			"options": "GL Entry",
			"width": 100
		},
	]
	return columns

# @frappe.whitelist()
# def check_against_linked_docs(transaction_list):
# 	list_transactions = []
# 	transaction_list = json.loads(transaction_list)
# 	for trnx in set(transaction_list):
# 		trn = trnx.split("||")
# 		voucher_type = trn[0]
# 		voucher_no = trn[1]
# 		cbs_doctypes = []
# 		for doc in frappe.db.get_all("Transaction Mapping", filters={"transaction_type": ["not in", ("IGNORE",  "", None)]}, fields=["name"]):
# 			cbs_doctypes.append(doc.name)
# 		if frappe.db.exists("GL Entry", {"voucher_no": voucher_no, "is_cancelled": 0}):
# 			#Checking Forward Linked Transactions-----
# 			for f_link in frappe.db.get_all("GL Entry", filters={"voucher_type": voucher_type, "is_cancelled": 0, "against_voucher": voucher_no, "voucher_no": ["!=", voucher_no]}, fields=["voucher_type", "voucher_no"], group_by="voucher_no"):
# 				if not frappe.db.exists("CBS Entry Upload", {"voucher_no": f_link.voucher_no}) and f_link.voucher_type in cbs_doctypes:
# 					list_transactions.append(f_link.voucher_type+"||"+f_link.voucher_no)
# 			#Checking Backward Linked Transactions----
# 			for b_link in frappe.db.get_all("GL Entry", filters={"voucher_type": voucher_type, "is_cancelled": 0, "voucher_no": voucher_no, "against_voucher": ["!=", voucher_no]}, fields=["against_voucher_type", "against_voucher"], group_by="against_voucher"):
# 				if not frappe.db.exists("CBS Entry Upload", {"voucher_no": b_link.against_voucher}) and (b_link.against_voucher_type in cbs_doctypes) and frappe.db.exists("GL Entry", {"voucher_no": b_link.against_voucher}):
# 					list_transactions.append(b_link.against_voucher_type+"||"+b_link.against_voucher)
# 				# if frappe.db.exists("GL Entry", {"voucher_no": b_link.against_voucher}):
#	return list_transactions

@frappe.whitelist()
def check_against_linked_docs(transaction_list):
    if isinstance(transaction_list, str):
        transaction_list = json.loads(transaction_list)
        
    transaction_set = set(transaction_list)
    if not transaction_set:
        return []

    # 1. Fetch CBS Doctypes ONCE
    cbs_doctypes = {
        doc.name for doc in frappe.db.get_all(
            "Transaction Mapping",
            filters={"transaction_type": ["not in", ("IGNORE", "", None)]},
            fields=["name"]
        )
    }
    if not cbs_doctypes:
        return []

    # Parse voucher pairs and map voucher_no to its expected voucher_type(s)
    voucher_map = {}
    for trnx in transaction_set:
        if "||" in trnx:
            v_type, v_no = trnx.split("||", 1)
            voucher_map.setdefault(v_no, set()).add(v_type)
            
    voucher_nos = list(voucher_map.keys())
    if not voucher_nos:
        return []

    # 2. Bulk check which input vouchers exist in GL Entry (is_cancelled = 0)
    existing_res = frappe.db.get_all(
        "GL Entry",
        filters={"voucher_no": ["in", voucher_nos], "is_cancelled": 0},
        fields=["voucher_no"],
        group_by="voucher_no"
    )
    existing_vouchers = {r.voucher_no for r in existing_res}
    if not existing_vouchers:
        return []

    list_transactions = set()

    # 3. BULK FETCH ALL FORWARD LINKS in a single query
    forward_links = frappe.db.get_all(
        "GL Entry",
        filters={
            "against_voucher": ["in", list(existing_vouchers)],
            "is_cancelled": 0,
        },
        fields=["voucher_type", "voucher_no", "against_voucher"]
    )

    # Filter forward links in memory
    valid_forward_links = []
    for fl in forward_links:
        expected_types = voucher_map.get(fl.against_voucher, set())
        if fl.voucher_type in expected_types and fl.voucher_no != fl.against_voucher:
            valid_forward_links.append(fl)

    if valid_forward_links:
        f_target_nos = [fl.voucher_no for fl in valid_forward_links]
        cbs_f_existing = {
            r.voucher_no for r in frappe.db.get_all(
                "CBS Entry Upload",
                filters={"voucher_no": ["in", f_target_nos]},
                fields=["voucher_no"]
            )
        }
        for fl in valid_forward_links:
            if fl.voucher_no not in cbs_f_existing and fl.voucher_type in cbs_doctypes:
                list_transactions.add(f"{fl.voucher_type}||{fl.voucher_no}")

    # 4. BULK FETCH ALL BACKWARD LINKS in a single query
    backward_links = frappe.db.get_all(
        "GL Entry",
        filters={
            "voucher_no": ["in", list(existing_vouchers)],
            "is_cancelled": 0,
        },
        fields=["voucher_type", "voucher_no", "against_voucher", "against_voucher_type"]
    )

    # Filter backward links in memory
    valid_backward_links = []
    for bl in backward_links:
        expected_types = voucher_map.get(bl.voucher_no, set())
        if bl.voucher_type in expected_types and bl.against_voucher and bl.against_voucher != bl.voucher_no:
            valid_backward_links.append(bl)

    if valid_backward_links:
        b_target_nos = [bl.against_voucher for bl in valid_backward_links]
        
        cbs_b_existing = {
            r.voucher_no for r in frappe.db.get_all(
                "CBS Entry Upload",
                filters={"voucher_no": ["in", b_target_nos]},
                fields=["voucher_no"]
            )
        }
        gl_b_existing = {
            r.voucher_no for r in frappe.db.get_all(
                "GL Entry",
                filters={"voucher_no": ["in", b_target_nos]},
                fields=["voucher_no"],
                group_by="voucher_no"
            )
        }

        for bl in valid_backward_links:
            av = bl.against_voucher
            av_type = bl.against_voucher_type
            if av and (av not in cbs_b_existing) and (av_type in cbs_doctypes) and (av in gl_b_existing):
                list_transactions.add(f"{av_type}||{av}")

    return list(list_transactions)

