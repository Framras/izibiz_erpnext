# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""Take received e-Fatura or e-İrsaliye again from İzibiz, from a date (trebelge's "Gelen
e-Belgeleri Yeniden Al", through ``Izibiz.refetch_incoming``).

İzibiz is asked day by day for every document that reached it that day (DATE_TYPE CREATE,
READ_INCLUDED), received or not; its search has no paging, so a day is asked once and a full
answer (INCOMING_LIMIT) is reported as possibly incomplete. Each document the system does not hold
(by UUID) is stored as the scheduled fetch stores it; the others are left as they are. Nothing is
marked at İzibiz: the documents taken again were marked when first received, and one never
received is marked by the next scheduled fetch, which finds it stored.
"""

from __future__ import annotations

from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import getdate, today
from trebelge.integrators import Refetched
from trebelge.received import is_stored

from izibiz_erpnext import despatch_receiving, receiving
from izibiz_erpnext.izibiz_soap import INCOMING_LIMIT, IzibizSoapClient

# e-Belge type -> (the client call, the store)
KINDS = {
	"e-Fatura": ("incoming_invoices", receiving.store),
	"e-İrsaliye": ("incoming_despatches", despatch_receiving.store),
}


def refetch(company: str, document_type: str, start: date) -> Refetched:
	call, store = KINDS[document_type]
	client = IzibizSoapClient.for_company(company)
	result = Refetched()
	day, last = getdate(start), getdate(today())
	while day <= last:
		rows = getattr(client, call)(day=day)
		result.listed += len(rows)
		if len(rows) >= INCOMING_LIMIT:
			result.incomplete_days.append(day.isoformat())
		for row in rows:
			if not row.get("uuid") or not row.get("content"):
				frappe.log_error(
					title=_("Yeniden alınan belge içeriksiz: {0}").format(row.get("id") or row.get("uuid")),
					message=frappe.as_json({k: v for k, v in row.items() if k != "content"}),
				)
				result.failed += 1
			elif is_stored(row["uuid"]):
				continue
			elif receiving.try_store(store, company, row):
				result.added += 1
			else:
				result.failed += 1
		frappe.db.commit()  # nosemgrep: each day is kept, whatever happens to the next
		day += timedelta(days=1)
	return result
