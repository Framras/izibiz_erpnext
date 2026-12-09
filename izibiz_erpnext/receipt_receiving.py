# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""Receive the receivers' answers (ReceiptAdvice, "İrsaliye Yanıtı") to our e-İrsaliye: the
connection only.

As for incoming despatches (``despatch_receiving``): a scheduled job (or trebelge's "Gelen
e-Belgeleri Al") asks İzibiz for answers not yet marked as received (GetReceiptAdvice). Each one's
XML is handed to trebelge, which keeps it as a "TR GIB Gelen e-Belge" and shows its result on our
sending record of the e-İrsaliye (trebelge.received). They are marked as received
(MarkReceiptAdvice) only after the records are committed.
"""

from __future__ import annotations

from functools import partial
from typing import Any

import frappe
from frappe import _
from trebelge.received import is_stored

from izibiz_erpnext.integrator import NAME
from izibiz_erpnext.izibiz_soap import IzibizSoapClient
from izibiz_erpnext.receiving import SETTINGS_DOCTYPE, _arrival


def fetch_all() -> None:
	"""Scheduled: fetch new e-İrsaliye answers for every company with İzibiz enabled."""
	for company in frappe.get_all(SETTINGS_DOCTYPE, filters={"enabled": 1}, pluck="name"):
		enqueue_fetch(company)


def enqueue_fetch(company: str) -> None:
	if not frappe.db.get_value(SETTINGS_DOCTYPE, company, "enabled"):
		frappe.throw(_("{0} için İzibiz bağlantısı kapalı.").format(company))
	frappe.enqueue(
		"izibiz_erpnext.receipt_receiving.fetch_incoming_pages",
		queue="long",
		company=company,
		job_id=f"izibiz_incoming_receipt::{company}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def fetch_incoming_pages(company: str) -> int:
	"""Every page of new documents, as İzibiz recommends (see receiving.fetch_pages)."""
	from izibiz_erpnext.receiving import fetch_pages

	return fetch_pages(fetch_incoming, company)


def fetch_incoming(company: str) -> int:
	"""Store one batch of new e-İrsaliye answers; returns how many İzibiz listed."""
	from izibiz_erpnext.receiving import try_store

	client = IzibizSoapClient.for_company(company)
	receipts = client.incoming_receipts()
	received = []
	for row in receipts:
		if not row.get("uuid") or not row.get("content"):
			# Left unmarked, so İzibiz lists it again next time.
			frappe.log_error(
				title=_("Gelen irsaliye yanıtı içeriksiz: {0}").format(row.get("id") or row.get("uuid")),
				message=frappe.as_json({k: v for k, v in row.items() if k != "content"}),
			)
			continue
		if not is_stored(row["uuid"]) and not try_store(store, company, row):
			continue
		received.append(row["uuid"])
	if received:
		frappe.db.after_commit.add(partial(client.mark_receipts_received, received))
	return len(receipts)


def store(company: str, row: dict[str, Any]):
	"""Hand one listed answer to trebelge, which keeps it as a "TR GIB Gelen e-Belge"."""
	from trebelge.received import store_receipt

	return store_receipt(
		company,
		NAME,
		row["content"],
		{
			"uuid": row["uuid"],
			"number": row.get("id"),
			"issue_date": row.get("issue_date"),
			"sender": row.get("sender"),
			"despatch_uuid": row.get("despatch_advice_uuid"),
			"despatch_number": row.get("despatch_advice_id"),
			"received_on": _arrival(row.get("cdate")),
		},
	)
