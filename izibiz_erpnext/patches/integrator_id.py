import frappe

from izibiz_erpnext.integrator import NAME

SETTINGS = "TR GIB eBelge Company Settings"


def execute():
	"""Entegratör held the shown name "İzibiz"; it now holds the id."""
	for name in frappe.get_all(SETTINGS, filters={"integrator": "İzibiz"}, pluck="name"):
		frappe.db.set_value(SETTINGS, name, "integrator", NAME, update_modified=False)
