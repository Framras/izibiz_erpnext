# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""Receive incoming e-İrsaliye from İzibiz: the connection only.

As for incoming invoices (``receiving``): a scheduled job (or trebelge's "Gelen e-Belgeleri Al",
through ``Izibiz.fetch_incoming``) asks İzibiz for despatches not yet marked as received
(GetDespatchAdvice). Each one's XML is handed to trebelge, which keeps it as a "TR GIB Gelen
e-Belge" (trebelge.received): the record, its lines, the Purchase Receipt made from it and our
answer (İrsaliye Yanıtı), which trebelge sends through ``Izibiz.send_receipt_advice``. They are
marked as received (MarkDespatchAdvice) only after the records are committed.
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
	"""Scheduled: fetch new incoming despatches for every company with İzibiz enabled."""
	for company in frappe.get_all(SETTINGS_DOCTYPE, filters={"enabled": 1}, pluck="name"):
		enqueue_fetch(company)


def enqueue_fetch(company: str) -> None:
	if not frappe.db.get_value(SETTINGS_DOCTYPE, company, "enabled"):
		frappe.throw(_("{0} için İzibiz bağlantısı kapalı.").format(company))
	frappe.enqueue(
		"izibiz_erpnext.despatch_receiving.fetch_incoming_pages",
		queue="long",
		company=company,
		job_id=f"izibiz_incoming_despatch::{company}",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def fetch_incoming_pages(company: str) -> int:
	"""Every page of new documents, as İzibiz recommends (see receiving.fetch_pages)."""
	from izibiz_erpnext.receiving import fetch_pages

	return fetch_pages(fetch_incoming, company)


def fetch_incoming(company: str) -> int:
	"""Store one batch of new incoming despatches; returns how many İzibiz listed."""
	from izibiz_erpnext.receiving import try_store

	client = IzibizSoapClient.for_company(company)
	despatches = client.incoming_despatches()
	received = []
	for row in despatches:
		if not row.get("uuid") or not row.get("content"):
			# Left unmarked, so İzibiz lists it again next time.
			frappe.log_error(
				title=_("Gelen e-İrsaliye içeriksiz: {0}").format(row.get("id") or row.get("uuid")),
				message=frappe.as_json({k: v for k, v in row.items() if k != "content"}),
			)
			continue
		if not is_stored(row["uuid"]) and not try_store(store, company, row):
			continue
		received.append(row["uuid"])
	if received:
		frappe.db.after_commit.add(partial(client.mark_despatches_received, received))
	return len(despatches)


def store(company: str, row: dict[str, Any]):
	"""Hand one listed despatch to trebelge, which keeps it as a "TR GIB Gelen e-Belge"."""
	from trebelge.received import store_despatch

	return store_despatch(
		company,
		NAME,
		row["content"],
		{
			"uuid": row["uuid"],
			"number": row.get("id"),
			"issue_date": row.get("issue_date"),
			"despatch_date": row.get("actual_shipment_date"),
			"sender": row.get("sender"),
			"profile_id": row.get("profileid"),
			"received_on": _arrival(row.get("cdate")),
		},
	)
