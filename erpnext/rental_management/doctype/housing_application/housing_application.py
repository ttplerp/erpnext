# Copyright (c) 2023, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from datetime import datetime
from frappe.model.document import Document
from frappe.utils import add_to_date, get_last_day, flt, getdate, cint
from frappe import _
from frappe.model.mapper import get_mapped_doc
from erpnext.rental_management.doctype.api_setting.api_setting import get_cid_detail, get_civil_servant_detail


class HousingApplication(Document):
	def validate(self):
		self.check_agree()
		self.check_status()
		# self.check_salary()
		
		
		# if self.application_status == None or self.application_status== 'Pending':
		creation_time = frappe.utils.get_datetime(self.get('creation'))
		if creation_time and (frappe.utils.now_datetime() - creation_time).total_seconds() <= 2:
			self.validate_detail()
		self.check_employee_type()
		# self.validate_duplicate()
		
		# self.check_app_limit()
	
		# if creation_time and (frappe.utils.now_datetime() - creation_time).total_seconds() <= 2:
		self.generate_rank()
		# self.check_spouse_gross()
	
	def onload(self):
		# Initialize the gross salary values
		gross_sal = 0.0
		spouse_gross = 0.0

		# Assign values if they exist
		if self.gross_salary:
			gross_sal = self.gross_salary
		if self.spouse_gross_salary and self.marital_status=='Married':
			spouse_gross = self.spouse_gross_salary
		if self.spouse_gross_salary and self.marital_status!='Married':
			spouse_gross = 0
		

		# Calculate total gross salary
		self.total_gross_salary = flt(gross_sal, 2) + flt(spouse_gross, 2)

	def on_update(self):	
		if self.application_status != "Pending" and self.docstatus == 0:
			frappe.db.set_value("Housing Application", self.name, "applicant_rank", 0)
			self.update_ranks()
		self.reload()
			
	def check_status(self):
		action = frappe.request.form.get('action')
		if action and action in ("Submit"):
			if self.application_status=="Pending":
				frappe.throw("Cannot submit while the application status is still pending")
	# def check_employee_type(self):
	# 	creation_time = frappe.utils.get_datetime(self.get('creation'))
	# 	if creation_time and (frappe.utils.now_datetime() - creation_time).total_seconds() <= 2 and not self.employment_type == "Civil Servant":
	# 		# frappe.throw("New applications for civil servants are temporarily suspended, due to a substantial backlog")
	# 		frappe.throw("Applications are currently only allowed for Civil Servants")
   
	# 	if creation_time and (frappe.utils.now_datetime() - creation_time).total_seconds() <= 2 and self.work_station not in ("Samdrup Jongkhar","Phuentsholing")  :
	# 		frappe.throw("Applications are currently only allowed for Samdrup Jongkhar and Phuentsholing")
   
	def check_employee_type(self):
		creation_time = frappe.utils.get_datetime(self.get('creation'))
		# if creation_time and (frappe.utils.now_datetime() - creation_time).total_seconds() <= 2 and not self.employment_type == "Civil Servant":
		# 	# frappe.throw("New applications for civil servants are temporarily suspended, due to a substantial backlog")
		# 	frappe.throw("Applications are currently only allowed for Civil Servants")
			# frappe.flags.in_web_form = True
		if frappe.flags.in_web_form:
			dzongkhags = frappe.get_all(
				"Dzongkhag",
				filters={
					"allow_in_online_housing_application": 1
				},
				fields=[
					"name",
					"allow_for_civil_servant",
					"allow_for_corporate_and_private"
				]
			)

			allowed_dzongkhags = [row.name for row in dzongkhags]

			if not allowed_dzongkhags:
				frappe.throw("Applications are currently not open for any Dzongkhag")

			work_station = self.work_station
			employment_type = self.employment_type

			if work_station not in allowed_dzongkhags:
				if len(allowed_dzongkhags) == 1:
					allowed_names = allowed_dzongkhags[0]
				else:
					allowed_names = (
						", ".join(allowed_dzongkhags[:-1])
						+ " and "
						+ allowed_dzongkhags[-1]
					)

				frappe.throw(
					"Applications are currently only allowed for {0}".format(
						allowed_names
					)
				)

			dzongkhag = next(
				row for row in dzongkhags if row.name == work_station
			)

			if (
				employment_type == "Civil Servant"
				and not cint(dzongkhag.allow_for_civil_servant)
			):
				frappe.throw("Applications currently not open for Civil Servant")

			elif (
				employment_type == "Corporation, Private and etc"
				and not cint(dzongkhag.allow_for_corporate_and_private)
			):
				frappe.throw(
					"Applications currently not open for Corporation, Private and etc"
				)
		else:
			allowed_dzongkhags = frappe.get_all(
				"Dzongkhag",
				filters={"allow_in_allotment": 1},
				pluck="name"
			)
			
			if self.work_station not in allowed_dzongkhags:
				if len(allowed_dzongkhags) == 1:
					allowed_names = allowed_dzongkhags[0]
				elif len(allowed_dzongkhags) == 2:
					allowed_names = " and ".join(allowed_dzongkhags)
				else:
					allowed_names = (
						", ".join(allowed_dzongkhags[:-1])
						+ " and "
						+ allowed_dzongkhags[-1]
					)
				frappe.throw(f"Applications are currently only allowed for {allowed_names}")

			# if creation_time and (frappe.utils.now_datetime() - creation_time).total_seconds() <= 2:
			gross_sal = 0.0
			spouse_gross = 0.0

			# Assign values if they exist
			if self.gross_salary:
				gross_sal = self.gross_salary
			if self.spouse_gross_salary:
				spouse_gross = self.spouse_gross_salary
			self.total_gross_salary = flt(gross_sal, 2) + flt(spouse_gross, 2)
			if self.work_station in allowed_dzongkhags:
				if self.employment_type == "Civil Servant" and frappe.db.get_value("Dzongkhag", self.work_station, "civil_servant_allotment") == 0:
					# # frappe.throw(str(self.total_gross_salary))
					# # if self.total_gross_salary < 80001:
					# # frappe.throw("Only total gross salary above Nu.800001 are open for civil servant ")
					# if frappe.utils.now_datetime() >= datetime(2026, 3, 9):
					# 	# frappe.throw(str(self.total_gross_salary))
					# 	if self.total_gross_salary < 80001:
					# 		frappe.throw("Currently, applications are open only for the Class 1A category for civil servants in Thimphu, and your gross income does not meet the eligibility criteria for this category.")
					# 	if self.total_gross_salary > 300000:
					# 		frappe.throw("Currently, applications are open only for the Class 1A category for civil servants in Thimphu, and your gross income does not meet the eligibility criteria for this category.")
					# else: 

					frappe.throw("Applications currently not open for Civil Servant")
				elif self.employment_type == "Corporation, Private and etc" and frappe.db.get_value("Dzongkhag", self.work_station, "corporate_and_private_allotment") == 0:
					# if self.total_gross_salary > 16000:
					# 	frappe.throw("only total gross salary Nu.16000 and below is open for Private and Corporate")
					frappe.throw("Applications currently not open for Corporation, Private and etc")
				
			# if creation_time and (frappe.utils.now_datetime() - creation_time).total_seconds() <= 2:
			# 	if self.employment_type == "Corporation, Private and etc":
			# 		frappe.throw("Not Eligible right now")
	
	def check_app_limit(self):
		limit = frappe.db.sql('''
						select name from `tabHousing Application` where work_station="Thimphu" and employment_type="Corporation, Private and etc"
						and application_status="Pending"

						''')
		if self.is_new() and len(limit) > 29:
			frappe.throw("The number of applications has reached the limit of 30 for now.")

	def check_salary(self):
		gross_salary = float(self.gross_salary) if self.gross_salary else 0
		spouse_gross_salary = float(self.spouse_gross_salary) if self.spouse_gross_salary else 0
  
		if self.employment_type == "Civil Servant":
			data1=get_civil_servant_detail(cid=self.cid)
			if data1:
				if 'GrossPay' in data1:
					gross_salary = data1['GrossPay']
				else:
					gross_salary = 0
			if self.spouse_cid:
				data2=get_civil_servant_detail(cid=self.spouse_cid)
				if data2:
					if 'GrossPay' in data2:
						spouse_gross_salary = data2['GrossPay']
					else:
						spouse_gross_salary =0
		
		total_salary = float(gross_salary) + float(spouse_gross_salary)
		# frappe.throw(str(total_salary))
		
		grade = self.grade
		
		if self.is_new() and total_salary >= 80000 and grade not in  ('ES3','EX3','ES2','EX2','ES1','EX1') and self.work_station not in ("Thimphu"):
			frappe.throw("Since the total gross salary exceeds Nu.80000, you are not applicable. These criteria is only applicable in Thimphu for now")
		# if self.is_new() and total_salary > 16000:
		# 	frappe.throw("Private applicants of gross houshold income below Nu.16,000 is accepted for now")

	def update_ranks(self):
	# Fetch the applicant list filtered by application_status, building_classification, and work_station, sorted by application_date_time
		applicant_list = frappe.get_all(
			"Housing Application",
			filters={
				"application_status": "Pending",
				"building_classification": self.building_classification,
				"work_station": self.work_station,
				"employment_type":self.employment_type
			},
			fields=["name", "application_date_time", "building_classification"],
			order_by="application_date_time ASC"
		)

		# Initialize rank counters for different building classifications
		rank_counters = {
			"Class IA": 1,
			"Class IB": 1,
			"Class II": 1,
			"Class III": 1,
			"Class IV": 1,
			"Class V": 1,
			# Add more classes as needed
		}

		for applicant in applicant_list:
			# Get the building classification of the applicant
			building_classification = applicant.get("building_classification")

			# Check if the building classification is in the rank_counters dictionary
			if building_classification in rank_counters:
				# Update the rank for the current applicant
				frappe.db.set_value("Housing Application", applicant.get("name"), "applicant_rank", rank_counters[building_classification])
				
				# Increment the rank counter for the current building classification
				rank_counters[building_classification] += 1	


	def validate_detail(self):
		#citizenship Detail
		data=get_cid_detail(cid=self.cid)
		if data:
			if data['firstName'] and data['middleName'] and data['lastName']:
				self.applicant_name = data['firstName'] + " " + data['middleName'] + " " + data['lastName']
			elif data['firstName'] and data['lastName']:
				self.applicant_name = data['firstName'] + " " + data['lastName']
			elif data['firstName']:
				self.applicant_name = data['firstName']
			self.gender = "Male" if data['gender'] == "M" else "Female"
			self.dzongkhag = data['dzongkhagName']
			self.gewog = data['gewogName']
			self.village = data['permanentVillagename']

		if self.employment_type == "Civil Servant":
			#Civil Servant Deail
			data1=get_civil_servant_detail(cid=self.cid)
			if data1:
				self.grade = data1['PositionLevel']
				if 'OperatingUnit' in data1:
					self.ministry_agency = data1['OperatingUnit']
				if 'DeptName' in data1:
					self.department = data1['DeptName']
				if 'EmpID' in data1:
					self.employee_id = data1['EmpID']
				if 'Designation' in data1:
					self.designation = data1['Designation']
				# self.email_id = data1['Email']
				# self.mobile_no = data1['MobileNo']
				if 'GrossPay' in data1:
					self.gross_salary = data1['GrossPay']
		
		if self.marital_status == "Married":
			data2=get_cid_detail(cid=self.spouse_cid)
			if data2:
				if data2['firstName'] and data2['middleName'] and data2['lastName']:
					self.spouse_name = data2['firstName'] + " " + data2['middleName'] + " " + data2['lastName']
				elif data2['firstName'] and data2['lastName']:
					self.spouse_name = data2['firstName'] + " " + data2['lastName']
				elif data2['firstName']:
					self.spouse_name = data2['firstName']
				self.spouse_dob = data2['dob']
				self.spouse_dzongkhag = data2['dzongkhagName']
				self.spouse_gewog = data2['gewogName']
				self.spouse_village = data2['permanentVillagename']
				
			if self.spouse_employment_type=="Civil Servant":
				data3=get_civil_servant_detail(cid=self.spouse_cid)
				if data3:
					self.spouse_designation = data3['positionTitle']
					self.spouse_grade = data3['PositionLevel']
					self.spouse_ministry = data3['OrganogramLevel1']
					self.spouse_department = data3['OrganogramLevel2']
					self.spouse_gross_salary = data3['GrossPay']

	def on_submit(self):
		pass

	 
	def check_agree(self):
		if not self.agree:
			frappe.throw("You must <b>Agree to Terms</b> in order to submit the application")
		# if self.employment_type != "Civil Servant" and self.work_station != "Thimphu":
		# 	frappe.throw("Housing Application for <b>Non Civil Servant</b> are accepted only for <b>Thimphu</b>")

	def generate_rank(self):
		gross_income = flt(self.gross_salary, 2) + flt((self.spouse_gross_salary) if self.marital_status == "Married" else 0, 2)
		# frappe.msgprint(str(gross_income))
		# Using parameterized queries to prevent SQL injection
		building_class_result = frappe.db.sql("""
			SELECT name 
			FROM `tabBuilding Classification`
			WHERE %s BETWEEN minimum_income AND maximum_income
		""", (gross_income,))
		
		if not building_class_result or not building_class_result[0]:
			frappe.throw("Building Classification not found")
		
		building_class = building_class_result[0][0]

		if frappe.db.get_value("Building Classification", building_class, "allow_in_housing_application") == 0:
			frappe.throw("Currently, applications are not open for Building Classification: <b>{0}</b>".format(building_class))

		self.building_classification = building_class

		if not self.applicant_rank:
			highest_rank_result = frappe.db.sql("""
				SELECT MAX(applicant_rank) AS ranking 
				FROM `tabHousing Application`
				WHERE employment_type=%s
				AND building_classification=%s
				AND work_station=%s
				AND application_status = 'Pending'
			""", (self.employment_type, self.building_classification, self.work_station))
			
			if highest_rank_result and highest_rank_result[0][0] is not None:
				self.applicant_rank = cint(highest_rank_result[0][0]) + 1
			else:
				self.applicant_rank = 1

	def check_spouse_gross(self):
		if (self.marital_status!="Married") :
			self.spouse_gross_salary = 0
	def validate_duplicate(self):
		exists = frappe.db.exists("Housing Application", {
			"cid": self.cid,
			# "name": ("!=", self.name),
			# "docstatus": ("<", 2),  # Ensures only submitted (docstatus 1) or draft (docstatus 0) records are considered
			"application_status": "Pending",
			# "work_station": self.work_station,
			})

		if exists and frappe.flags.in_web_form:
			work_station = frappe.db.get_value(
				"Housing Application",
				{
					"cid": self.cid,
					"application_status": "Pending"
				},
				"work_station"
			)

			frappe.throw(
				"Applicant with <b>CID No. {0}</b> has already registered "
				"for a Housing Application under <b>{1} Dzongkhag (Work Station)</b>. For any query, contact the concerned official.".format(
					self.cid,
					work_station
				)
			)
			
		if self.is_new() and frappe.db.exists("Tenant Information", {"tenant_cid":self.cid, "status":"Allocated", "docstatus":("!=", 2)}):
			frappe.throw("Applicant with <b>CID No. {} </b> is an active  tenant in Tenant Information".format(self.cid))

@frappe.whitelist()
def make_tenant_information(source_name, target_doc=None):
	def set_missing_values(obj, target, source_parent):
		if obj.employment_type == "Civil Servant":
			target.ministry_and_agency = obj.ministry_agency
			target.tenant_department = obj.department
		else:
			target.agency = obj.agency

		if obj.flat_no:
			block_no=frappe.db.get_value("Flat No", obj.flat_no, "block_no")
			target.block_no=block_no
			target.locations=frappe.db.get_value("Block No", block_no, "location")
			target.flat_no=obj.flat_no

		if obj.employment_type=="Civil Servant":
			pass

		target.employee_id=""

	doc = get_mapped_doc("Housing Application", source_name, {
			"Housing Application": {
				"doctype": "Tenant Information",
				"field_map": {
					"name": "housing_application",
					"applicant_name":"tenant_name",
					"cid":"tenant_cid",
					"phone_no":"mobile_no",
					"email":"email_id",
				},
				"postprocess": set_missing_values,
			},
	}, target_doc, ignore_permissions=True)
	return doc
	
def get_permission_query_conditions(user):
	if not user: user = frappe.session.user
	user_roles = frappe.get_roles(user)

	if user == "Administrator" or "System Manager" in user_roles or "Stock Master" in user_roles or "Allotment Manager" in user_roles: 
		return

	return """(
		exists(select 1
			from `tabEmployee` e, `tabAssign Branch` ab, `tabBranch Item` bi
			where e.user_id = '{user}'
			and ab.employee = e.name
			and bi.parent = ab.name
			and bi.branch = `tabHousing Application`.work_station)
	)""".format(user=user)
