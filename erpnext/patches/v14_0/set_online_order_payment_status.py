# Added by Gagen
import frappe


def execute():
	frappe.db.sql(
		"""
		update `tabOnline Order Payment` p
		left join `tabOnline Order` o on o.name = p.online_order
		set p.status = case
			when p.docstatus = 0 then 'Draft'
			when p.docstatus = 2 then 'Cancelled'
			when o.status in ('Payment verified', 'Ready for pickup', 'Delivered') then o.status
			else 'Payment verified'
		end
		"""
	)
