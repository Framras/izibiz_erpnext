"""Izibiz Settings' series prefixes and templates move to trebelge's company series table.

Before, Izibiz Settings held one prefix per type (invoice, e-Arşiv, e-İrsaliye, irsaliye yanıtı)
and one template per channel. Now "TR GIB eBelge Company Settings → Seriler" holds any number of
series per type. Each company's old values become its default series; a company that already has
series is left alone, so the patch can run again.
"""

import frappe

OLD = (
	"invoice_series_prefix",
	"earchive_series_prefix",
	"despatch_series_prefix",
	"receipt_series_prefix",
	"efatura_xslt",
	"earchive_xslt",
	"edespatch_xslt",
)
SETTINGS = "TR GIB eBelge Company Settings"


def execute():
	if not frappe.db.table_exists("TR GIB eBelge Series"):
		return
	from trebelge.series import template_from_file

	columns = [c for c in OLD if frappe.db.has_column("Izibiz Company Settings", c)]
	if not columns:
		return
	for old in frappe.get_all("Izibiz Company Settings", fields=["name", "company", *columns]):
		company = old.company or old.name
		if frappe.db.exists(SETTINGS, company) and frappe.get_all(
			"TR GIB eBelge Series", filters={"parenttype": SETTINGS, "parent": company}, limit=1
		):
			continue
		rows = []
		for kind, prefix, xslt in (
			("e-Fatura", old.get("invoice_series_prefix"), old.get("efatura_xslt")),
			("e-Arşiv", old.get("earchive_series_prefix"), old.get("earchive_xslt") or old.get("efatura_xslt")),
			("e-İrsaliye", old.get("despatch_series_prefix"), old.get("edespatch_xslt")),
			("İrsaliye Yanıtı", old.get("receipt_series_prefix"), None),
		):
			prefix = (prefix or "").strip().upper()
			if prefix and prefix not in {r["prefix"] for r in rows}:
				template = template_from_file(kind, xslt, f"{kind} {prefix}") if xslt else None
				rows.append({"document_type": kind, "prefix": prefix, "template": template, "is_default": 1, "start_counter": 1})
		if not rows:
			continue
		settings = (
			frappe.get_doc(SETTINGS, company)
			if frappe.db.exists(SETTINGS, company)
			else frappe.get_doc({"doctype": SETTINGS, "company": company})
		)
		for row in rows:
			settings.append("series", row)
		settings.flags.ignore_permissions = True
		settings.save()
