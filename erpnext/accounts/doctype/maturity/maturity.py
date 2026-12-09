# Copyright (c) 2024, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import flt, cint, money_in_words, date_diff, nowdate
from erpnext.accounts.general_ledger import make_gl_entries
from frappe.utils.data import get_first_day, get_last_day, add_years, date_diff, now, today, getdate
from frappe.model.mapper import get_mapped_doc
from datetime import datetime
from erpnext.custom_utils import get_date_diff
import calendar

class Maturity(Document):
	def validate(self):
		self.validate_existing()
		self.get_days()
		self.calculate_interest_amount()

	def on_submit(self):
		self.post_journal_entry()

	def before_cancel(self):
		if self.journal_entry:
			for jv in str(self.journal_entry).split(", "):
				doc = frappe.get_doc("Journal Entry", jv)
				self.journal_entry = None
				if doc.docstatus == 1:
					doc.cancel()
		for a in frappe.db.sql("""
					select name from `tabGL Entry` where against_voucher = '{}'
					""".format(self.name),as_dict=1):
			frappe.db.sql("update `tabGL Entry` set against_voucher = NULL where name = '{}'".format(a.name))
				

	def validate_existing(self):
		if self.treasury_id:
			if frappe.db.get_value("Treasury", self.treasury_id, "docstatus") != 1:
				frappe.throw("Treasury {} should be submitted first".format(self.treasury_id))
		if not self.posting_date:
			frappe.throw("Please Enter Posting Date.")
		if datetime.strptime(str(self.posting_date),"%Y-%m-%d") < datetime.strptime(str(frappe.db.get_value("Treasury", self.treasury_id, "issue_date")), "%Y-%m-%d"):
			frappe.throw("Posting Date for maturity cannot be earlier than {}".format(frappe.db.get_value("Treasury", self.treasury_id, "issue_date")))
		exists = frappe.db.sql("""
                         select name from `tabMaturity` where
                         treasury_id = '{}' and name != '{}' and docstatus = 1
                         """.format(self.treasury_id, self.name),as_dict=1)
		if exists:
			exists = ", ".join(a.name for a in exists)
			frappe.throw("Maturity document for Treasury {0} already exists. Existing Document ID: {1}".format(self.treasury_id, exists, self.fiscal_year, self.month))

	def post_journal_entry(self):
		party_type = frappe.db.get_value("Treasury", self.treasury_id, "party_type")
		party = frappe.db.get_value("Treasury", self.treasury_id, "party")
		if not self.total_interest_amount:
			frappe.throw("Total Interest Amount should be greater than zero")

		credit_account_query = """
			SELECT tmi.credit_account
			FROM `tabTreasury Mapping Item` tmi
			JOIN `tabTreasury Mapping` tm ON tmi.parent = tm.name
			WHERE tmi.financial_schedule = 'Maturity'
			AND tm.party_type = %s
			AND tm.party = %s
			LIMIT 1
		"""
		debit_account_query = """
			SELECT tmi.debit_account
			FROM `tabTreasury Mapping Item` tmi
			JOIN `tabTreasury Mapping` tm ON tmi.parent = tm.name
			WHERE tmi.financial_schedule = 'Maturity'
			AND tm.party_type = %s
			AND tm.party = %s
			LIMIT 1
		"""

		intrest_account_query = """
			SELECT tmi.interest_account
			FROM `tabTreasury Mapping Item` tmi
			JOIN `tabTreasury Mapping` tm ON tmi.parent = tm.name
			WHERE tmi.financial_schedule = 'Maturity'
			AND tm.party_type = %s
			AND tm.party = %s
			LIMIT 1
		"""

		tds_account_query = """
			SELECT tmi.tds_account
			FROM `tabTreasury Mapping Item` tmi
			JOIN `tabTreasury Mapping` tm ON tmi.parent = tm.name
			WHERE tmi.financial_schedule = 'Maturity'
			AND tm.party_type = %s
			AND tm.party = %s
			LIMIT 1
		"""
		icredit_account_query = """
			SELECT tmi.credit_account
			FROM `tabTreasury Mapping Item` tmi
			JOIN `tabTreasury Mapping` tm ON tmi.parent = tm.name
			WHERE tmi.financial_schedule = 'Monthly Interest Accruals'
			AND tm.party_type = %s
			AND tm.party = %s
			LIMIT 1
		"""
		idebit_account_query = """
			SELECT tmi.debit_account
			FROM `tabTreasury Mapping Item` tmi
			JOIN `tabTreasury Mapping` tm ON tmi.parent = tm.name
			WHERE tmi.financial_schedule = 'Monthly Interest Accruals'
			AND tm.party_type = %s
			AND tm.party = %s
			LIMIT 1
		"""
		credit_account = frappe.db.sql(credit_account_query, (party_type, party))
		icredit_account = frappe.db.sql(icredit_account_query, (party_type, party))
		debit_account = frappe.db.sql(debit_account_query, (party_type, party))
		idebit_account = frappe.db.sql(idebit_account_query, (party_type, party))
		interest_account = frappe.db.sql(intrest_account_query, (party_type, party))
		tds_account = frappe.db.sql(tds_account_query, (party_type, party))

		if not credit_account:
			frappe.throw("Setup Credit Account in Treasury Mapping")
		if not debit_account:
			frappe.throw("Setup Debit Account in Treasury Mapping")
		if not interest_account:
			frappe.throw("Setup Interest Account in Treasury Mapping")
		if not tds_account:
			frappe.throw("Setup TDS Account in Treasury Mapping")

		voucher_type = "Journal Entry"
		voucher_series = "Journal Voucher"
		party_type = party_type
		party = party

		# remarks.append(("Note: {0}").format())
		# remarks_str = " ".join(remarks)

		# Posting Journal Entry
		je = frappe.new_doc("Journal Entry")
		je.update({
			"voucher_type": voucher_type,
			"naming_series": voucher_series,
			"title": f"Treasury Maturity - {self.name}",
			"user_remark": f"Note: Treasury Maturity - {self.name}",
			"posting_date": self.posting_date,
			"company": self.company,
			"total_amount_in_words": money_in_words(self.maturity_amount),
			"branch": self.branch
		})
		
		je.append("accounts", {
			"account": credit_account[0][0],
			"credit_in_account_currency": flt(frappe.db.get_value("Treasury", self.treasury_id, "principal_amount"),2),
			"credit": flt(frappe.db.get_value("Treasury", self.treasury_id, "principal_amount"),2),
			"cost_center": self.cost_center,
			"reference_type": "Treasury",
			"reference_name": self.treasury_id,
			"party_type": party_type,
			"party": party
		})
		je.append("accounts", {
			"account": interest_account[0][0],
			"credit_in_account_currency": flt(self.total_interest_amount,2),
			"credit": flt(self.total_interest_amount,2),
			"cost_center": self.cost_center,
			"reference_type": "Treasury",
			"reference_name": self.treasury_id,
			"party_type": party_type,
			"party": party
		})
		je.append("accounts", {
			"account": debit_account[0][0],
			"debit_in_account_currency": flt(self.maturity_amount-self.tds_amount,2),
			"debit": flt(self.maturity_amount-self.tds_amount,2),
			"cost_center": self.cost_center,
			"reference_type": "Treasury",
			"reference_name": self.treasury_id
		})
		if self.tds_amount > 0:
			je.append("accounts", {
				"account": tds_account[0][0],
				"debit_in_account_currency": flt(self.tds_amount,2),
				"cost_center": self.cost_center,
				"reference_type": "Treasury",
				"reference_name": self.treasury_id
			})

		# frappe.throw("Credit:\nPrinciple Amount: {} Total Interest: {}\nDebit:\n Maturity Amount - TDS Amount: {} TDS Amount: {}".format(str(flt(frappe.db.get_value("Treasury", self.treasury_id, "principal_amount"),2)), str(flt(self.total_interest_amount,2)), str(flt(self.maturity_amount-self.tds_amount,2)), str(flt(self.tds_amount,2))))

		je.insert()
		if flt(self.interest_amount) > 0:
			jemi = frappe.new_doc("Journal Entry")
			jemi.update({
				"voucher_type": voucher_type,
				"naming_series": voucher_series,
				"title": f"Treasury Interest Accrual - {self.name}",
				"user_remark": f"Note: Treasury Interest Accrual - {self.name}",
				"posting_date": self.posting_date,
				"company": self.company,
				"total_amount_in_words": money_in_words(self.interest_amount),
				"branch": self.branch,
				"business_activity": "Common"
			})
			
			jemi.append("accounts", {
				"account": icredit_account[0][0],
				"credit_in_account_currency": self.interest_amount,
				"cost_center": self.cost_center,
				"reference_type": "Treasury",
				"reference_name": self.treasury_id,
				"business_activity": "Common"
			})
			
			jemi.append("accounts", {
				"account": idebit_account[0][0],
				"debit_in_account_currency": self.interest_amount,
				"cost_center": self.cost_center,
				"reference_type": "Treasury",
				"reference_name": self.treasury_id,
				"party_type": party_type,
				"party": party,
				"business_activity": "Common"
			})

			jemi.insert()
			# Set a reference to the claim journal entry
			self.db_set("journal_entry", jemi.name+", "+je.name)
		else:
			self.db_set("journal_entry", je.name)
		frappe.msgprint("Journal Entry created. {}".format(frappe.get_desk_link("Journal Entry", je.name)))

	def calculate_interest_amount(self):
		self.total_interest_amount = self.maturity_amount = 0
		if not self.treasury_id:
			frappe.throw('Please select Treasury ID to calculate interest')
		# d2 = datetime.strptime(str(self.posting_date).split("-")[0]+"-12-31","%Y-%m-%d").date()
		# d3 = datetime.strptime(str(frappe.db.get_value("Treasury", self.treasury_id, "issue_date")).split("-")[0]+"-01-01","%Y-%m-%d").date()
		# days = ((d2-d3).days)+1
		# self.days = days
		treasury = frappe.get_doc("Treasury", self.treasury_id)
		# days = treasury.day
		# days_paid = frappe.db.sql("""
        #                     select sum(days) as days from `tabInterest Accrual` where treasury_id = '{}'
        #                     and name != '{}' and docstatus = 1
        #                     """.format(self.treasury_id, self.name),as_dict=1)
		# if days_paid:
		# 	days_paid = flt(days_paid[0].days)
		# else:
		# 	days_paid = 0
		# days -= days_paid
		# month = flt(str(self.posting_date).split("-")[1])
		# # days_in_month = flt(calendar.monthrange(int(2024), month)[1])
		# days_in_month = no_of_days_in_month = get_date_diff(get_first_day(getdate(self.posting_date)), get_last_day(getdate(self.posting_date)))
		# if days > days_in_month:
		# 	days = days_in_month
		# self.days = days
		d2 = datetime.strptime(str(self.posting_date).split("-")[0]+"-12-31","%Y-%m-%d").date()
		d3 = datetime.strptime(str(self.posting_date).split("-")[0]+"-01-01","%Y-%m-%d").date()
		days_in_year = date_diff(d2, d3)+1
		if treasury.type_of_instrument in ("CP", "T-Bill"):
			if not treasury.maturity_amount:
				frappe.throw("Please set maturity amount in Treasury Master Data for {}".format(treasury.name))
			self.interest_amount = flt(((flt(treasury.maturity_amount)-flt(treasury.principal_amount))/treasury.day)*self.days,2)
		elif frappe.db.get_value("Treasury", self.treasury_id, "party") == 'RGOB Bond':
			self.interest_amount = (flt(treasury.principal_amount)*flt(self.interest_rate*0.01)*flt(self.days))/flt(360)
		else:
			self.interest_amount = (flt(treasury.principal_amount)*flt(self.interest_rate*0.01)*flt(self.days))/flt(days_in_year)
		total_interest = frappe.db.sql("""
										select sum(ifnull(interest_amount,0)) as total_interest from `tabInterest Accrual` where docstatus = 1 and treasury_id = '{}'
										""".format(self.treasury_id),as_dict=1)
		if total_interest:
			total_interest = flt(total_interest[0].total_interest,2)
		else:
			total_interest = 0
		if frappe.db.get_value("Treasury", self.treasury_id, "is_existing") == 1:
			total_interest += flt(frappe.db.get_value("Treasury", self.treasury_id, "opening_accrued_interest"),2)
		self.total_interest_amount = total_interest
		self.total_interest_amount = flt(self.total_interest_amount + self.interest_amount, 2)
		if treasury.type_of_instrument == "T-Bill":
			self.tds_amount = flt((flt(treasury.maturity_amount)-flt(treasury.principal_amount)) * 0.1,2)
		elif treasury.type_of_instrument in ("FDR", "Bond"):
			self.tds_amount = flt(self.total_interest_amount * 0.1,2)
		elif treasury.type_of_instrument != "CP":
			self.tds_amount = flt(self.total_interest_amount * 0.05,2)
		else:
			self.tds_amount = 0
		# self.total_interest_amount -= self.tds_amount
		self.maturity_amount = flt(flt(frappe.db.get_value("Treasury", self.treasury_id, "principal_amount"),2) + self.total_interest_amount,2)
	@frappe.whitelist()
	def get_days(self):
		if not self.treasury_id:
			frappe.throw('Please select Treasury ID to calculate interest')
		# d2 = datetime.strptime(str(self.posting_date).split("-")[0]+"-12-31","%Y-%m-%d").date()
		d2 = datetime.strptime(str(self.posting_date),"%Y-%m-%d").date()
		# d3 = datetime.strptime(str(frappe.db.get_value("Treasury", self.treasury_id, "issue_date")).split("-")[0]+"-01-01","%Y-%m-%d").date()
		d3 = datetime.strptime(str(self.posting_date).split("-")[0]+"-"+str(self.posting_date).split("-")[1]+"-01","%Y-%m-%d").date()
		# days = ((d2-d3).days)+1
		# In case, if the Maturity and Issue date are in the same month And issue date if not the first day of the month
		issue_date = datetime.strptime(str(frappe.db.get_value("Treasury", self.treasury_id, "issue_date")),"%Y-%m-%d").date()
		if d2.month == issue_date.month and d2.year == issue_date.year and issue_date.day != 1:
			d3 = issue_date
		days = date_diff(d2, d3)
		self.days = days
		return days
	@frappe.whitelist()
	def get_month(self, posting_date):
		month = flt(str(self.posting_date).split("-")[1])
		if month == 1:
			return "Jan"
		elif month == 2:
			return "Feb"
		elif month == 3:
			return "Mar"
		elif month == 4:
			return "Apr"
		elif month == 5:
			return "May"
		elif month == 6:
			return "Jun"
		elif month == 7:
			return "Jul"
		elif month == 8:
			return "Aug"
		elif month == 9:
			return "Sep"
		elif month == 10:
			return "Oct"
		elif month == 11:
			return "Nov"
		elif month == 12:
			return "Dec"
