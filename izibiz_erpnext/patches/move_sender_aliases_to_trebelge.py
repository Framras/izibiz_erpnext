"""Izibiz Settings' sender mailboxes (GB) move to trebelge's company settings.

"TR GIB eBelge Company Settings" now holds the e-Fatura and e-İrsaliye sender mailboxes for any
integrator, and its Entegratör field names İzibiz. Each company's old values are copied where
trebelge's fields are still empty, so the patch can run again.
"""

import frappe

from izibiz_erpnext.integrator import NAME

SETTINGS = "TR GIB eBelge Company Settings"
MOVES = {"sender_alias": "efatura_sender_alias", "despatch_sender_alias": "eirsaliye_sender_alias"}


def execute():
	if not frappe.db.has_column(SETTINGS, "integrator"):
		return
	old_columns = [c for c in MOVES if frappe.db.has_column("Izibiz Company Settings", c)]
	for old in frappe.get_all("Izibiz Company Settings", fields=["name", "company", *old_columns]):
		company = old.company or old.name
		settings = (
			frappe.get_doc(SETTINGS, company)
			if frappe.db.exists(SETTINGS, company)
			else frappe.get_doc({"doctype": SETTINGS, "company": company})
		)
		for old_field, new_field in MOVES.items():
			if old.get(old_field) and not settings.get(new_field):
				settings.set(new_field, old.get(old_field))
		if not settings.integrator:
			settings.integrator = NAME
		settings.flags.ignore_permissions = True
		settings.save()
