# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""Fill "ERPNext İşlemi" of received e-documents from the ERPNext documents already linked."""

import frappe

NOT_PROCESSED = "İşlenmedi"


def status_of(docstatus: int | None) -> str:
	return {0: "Taslak", 1: "İşlendi"}.get(docstatus, NOT_PROCESSED)


def execute():
	for target, fields in (
		("Izibiz Gelen E-Fatura", (("purchase_invoice", "Purchase Invoice"), ("sales_invoice", "Sales Invoice"))),
		("Izibiz Gelen E-Irsaliye", (("purchase_receipt", "Purchase Receipt"),)),
	):
		for field, doctype in fields:
			rows = frappe.get_all(target, filters={field: ["is", "set"]}, fields=["name", field])
			docstatus = dict(
				frappe.get_all(
					doctype,
					filters={"name": ["in", [row[field] for row in rows] or [""]]},
					fields=["name", "docstatus"],
					as_list=True,
				)
			)
			for row in rows:
				status = status_of(docstatus.get(row[field])) if row[field] in docstatus else NOT_PROCESSED
				frappe.db.set_value(target, row.name, "erp_status", status, update_modified=False)
