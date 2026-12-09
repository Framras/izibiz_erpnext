# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""Receive incoming e-Fatura from İzibiz: the connection only.

A scheduled job (or trebelge's "Gelen Faturaları Al" button, through ``Izibiz.fetch_incoming``)
asks İzibiz for incoming invoices not yet marked as received (GetInvoice). Each one's XML is
handed to trebelge, which keeps it as a "TR GIB Gelen e-Belge" (trebelge.received): the record,
its lines, the drafts made from it and its KABUL / RED, which trebelge sends through
``Izibiz.answer_invoice``. Only after the records are committed are the invoices marked as
received at İzibiz (MarkInvoice), so an invoice is never marked without being stored; one that
is listed again is recognised by its UUID and not stored twice.
"""

from __future__ import annotations

from datetime import datetime
from functools import partial
from typing import Any

import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime
from trebelge.received import DOCTYPE, is_stored

from izibiz_erpnext.integrator import NAME
from izibiz_erpnext.izibiz_soap import IzibizSoapClient

SETTINGS_DOCTYPE = "Izibiz Company Settings"


def fetch_all() -> None:
	"""Scheduled: fetch new incoming invoices for every company with İzibiz enabled."""
	for company in frappe.get_all(SETTINGS_DOCTYPE, filters={"enabled": 1}, pluck="name"):
		enqueue_fetch(company)


def enqueue_fetch(company: str) -> None:
	if not frappe.db.get_value(SETTINGS_DOCTYPE, company, "enabled"):
		frappe.throw(_("{0} için İzibiz bağlantısı kapalı.").format(company))
	frappe.enqueue(
		"izibiz_erpnext.receiving.fetch_incoming_pages",
		queue="long",
		company=company,
		job_id=f"izibiz_incoming::{company}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


# İzibiz: while a call returns a full page (100), call again; documents marked as received drop out
# of the next page. The cap stops a page that stays full (e.g. documents left unmarked on purpose).
MAX_PAGES = 20


def fetch_pages(fetch, company: str) -> int:
	"""Run ``fetch(company)`` page by page until İzibiz returns less than a full page."""
	from izibiz_erpnext.izibiz_soap import INCOMING_LIMIT

	listed = 0
	for _page in range(MAX_PAGES):
		count = fetch(company)
		listed += count
		if count < INCOMING_LIMIT:
			break
		# Commits the page and runs its after-commit marking, so the next page holds new documents.
		frappe.db.commit()  # nosemgrep
	return listed


def try_store(store, company: str, row: dict[str, Any]) -> bool:
	"""Store one listed document. A failure is logged and does not hold up the others; the document
	stays unmarked, so İzibiz lists it again next time."""
	savepoint = "izibiz_erpnext_store"
	frappe.db.savepoint(savepoint)
	try:
		store(company, row)
	except Exception:
		frappe.db.rollback(save_point=savepoint)
		frappe.log_error(title=_("Gelen belge kaydedilemedi: {0}").format(row.get("id") or row["uuid"]))
		return False
	return True


def fetch_incoming_pages(company: str) -> int:
	return fetch_pages(fetch_incoming, company)


def fetch_incoming(company: str) -> int:
	"""Store one batch of new incoming invoices; returns how many İzibiz listed."""
	client = IzibizSoapClient.for_company(company)
	invoices = client.incoming_invoices()
	received = []
	for row in invoices:
		if not row.get("uuid") or not row.get("content"):
			# Left unmarked, so İzibiz lists it again next time.
			frappe.log_error(
				title=_("Gelen e-Fatura içeriksiz: {0}").format(row.get("id") or row.get("uuid")),
				message=frappe.as_json({k: v for k, v in row.items() if k != "content"}),
			)
			continue
		if not is_stored(row["uuid"]) and not try_store(store, company, row):
			continue
		received.append(row["uuid"])
	if received:
		frappe.db.after_commit.add(partial(client.mark_received, received))
	return len(invoices)


def store(company: str, row: dict[str, Any]):
	"""Hand one listed invoice to trebelge, which keeps it as a "TR GIB Gelen e-Belge"."""
	from trebelge.received import store_invoice

	return store_invoice(
		company,
		NAME,
		row["content"],
		{
			"uuid": row["uuid"],
			"number": row.get("id"),
			"issue_date": row.get("issue_date"),
			"sender": row.get("sender"),
			"sender_name": row.get("supplier"),
			"profile_id": row.get("profileid"),
			"invoice_type_code": row.get("invoice_type_code"),
			"payable_amount": row.get("payable_amount"),
			"currency": row.get("currency"),
			"received_on": _arrival(row.get("cdate")),
		},
	)


def _arrival(cdate: str | None) -> datetime:
	"""When the invoice reached İzibiz (HEADER CDATE, Turkish time); now if İzibiz does not say."""
	if cdate:
		try:
			return get_datetime(cdate[:19].replace("T", " "))
		except Exception:
			pass
	return now_datetime()


def _supplier(tax_id: str | None) -> str | None:
	"""The supplier with this tax number (used by the despatch receiving, still İzibiz's)."""
	if not tax_id:
		return None
	return frappe.db.get_value("Supplier", {"tax_id": tax_id, "disabled": 0}, "name")
