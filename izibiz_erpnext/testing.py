"""Test helpers: credentials made up for each test run, so no fixed username or password lives in the code."""

import frappe

USERNAME = f"test-{frappe.generate_hash(length=8)}"
PASSWORD = frappe.generate_hash(length=24)


def party(values: dict):
	"""A test Customer or Supplier, not inserted, with the site's own required custom fields filled.

	Another app on the site may require a field İzibiz knows nothing about (fiaerp's "First Letter",
	the first letter of the name, which numbers the account). A required custom Data field left
	empty gets the name's first letter, so the test's own record can be saved."""
	doc = frappe.get_doc(values)
	name = doc.get("customer_name") or doc.get("supplier_name") or "X"
	for df in frappe.get_meta(doc.doctype).fields:
		if df.reqd and df.get("is_custom_field") and df.fieldtype == "Data" and not doc.get(df.fieldname):
			doc.set(df.fieldname, name.lstrip("_ ")[:1].upper() or "X")
	return doc
