"""İzibiz's DocTypes carry the integrator's name ("Izibiz E-Belge", …).

DocType names are shared by all apps; generic names such as "E-Belge" would clash with another
integrator app. Runs before the model sync, so the renamed DocTypes (tables, links, attachments,
comments) are there when the new definitions load. Records keep their names (EB-…, GEF-…).
"""

import frappe

RENAMES = {
	"E-Belge": "Izibiz E-Belge",
	"E-Irsaliye": "Izibiz E-Irsaliye",
	"Gelen E-Fatura": "Izibiz Gelen E-Fatura",
	"Gelen E-Irsaliye": "Izibiz Gelen E-Irsaliye",
	"Gelen E-Irsaliye Satiri": "Izibiz Gelen E-Irsaliye Satiri",
	"Gelen Irsaliye Yaniti": "Izibiz Gelen Irsaliye Yaniti",
	"Gelen Irsaliye Yaniti Satiri": "Izibiz Gelen Irsaliye Yaniti Satiri",
}


def execute():
	for old, new in RENAMES.items():
		if frappe.db.exists("DocType", old) and not frappe.db.exists("DocType", new):
			frappe.rename_doc("DocType", old, new, force=True)
