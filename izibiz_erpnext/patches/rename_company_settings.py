"""İzibiz's settings split in two: the per-company record becomes "Izibiz Company Settings", and
"Izibiz Settings" becomes a Single holding the test and live server addresses for every company.

Runs before the model sync, so the renamed DocType (table, links, attachments, comments,
versions) is in place when the new definitions load and the Single can take the old name.
Passwords are stored by DocType name outside any DocType (``__Auth``), so they are moved here.
One table rename and one update: no data work, nothing is lost. The old address columns stay in
the table; the server addresses now come from the Single, whose defaults are İzibiz's published
addresses.
"""

import frappe

OLD = "Izibiz Settings"
NEW = "Izibiz Company Settings"


def execute() -> None:
	rename(OLD, NEW)


def rename(old: str, new: str) -> None:
	if not frappe.db.exists("DocType", old) or frappe.db.exists("DocType", new):
		return
	if frappe.db.get_value("DocType", old, "issingle"):
		return  # already the Single
	frappe.rename_doc("DocType", old, new, force=True)
	frappe.db.sql("update `__Auth` set doctype=%s where doctype=%s", (new, old))
