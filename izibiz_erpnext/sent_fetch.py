# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""What the company sent through İzibiz, for trebelge's "Gönderilmiş e-Belgeleri Al ve Eşleştir"
(``Izibiz.fetch_sent``, trebelge.sent_fetch).

İzibiz is asked day by day (DATE_TYPE CREATE, READ_INCLUDED, DIRECTION OUT), as for taking received
documents again (izibiz_erpnext.refetch): e-Fatura with GetInvoice, e-İrsaliye with
GetDespatchAdvice. Its search has no paging, so a full answer (INCOMING_LIMIT) is logged as
possibly incomplete. Nothing is stored or marked here: trebelge matches and keeps what it needs.
e-Arşiv is not offered yet: its listing (GetEArchiveInvoiceList / ReadFromArchive) is to be
checked on a test account first.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta

import frappe
from frappe import _
from frappe.utils import getdate

from izibiz_erpnext.izibiz_soap import INCOMING_LIMIT, IzibizSoapClient

# e-Belge type -> the client call
KINDS = {"e-Fatura": "incoming_invoices", "e-İrsaliye": "incoming_despatches"}


def fetch_sent(company: str, document_type: str, start: date, end: date) -> Iterator[tuple[str, bytes]]:
	call = getattr(IzibizSoapClient.for_company(company), KINDS[document_type])
	day, last = getdate(start), getdate(end)
	while day <= last:
		rows = call(day=day, direction="OUT")
		if len(rows) >= INCOMING_LIMIT:
			frappe.log_error(
				title=_("İzibiz: {0} günü gönderilmiş {1} listesi eksik olabilir").format(day.isoformat(), document_type),
				message=_("İzibiz bir seferde {0} belge verdi; o günün geri kalanı alınamadı.").format(INCOMING_LIMIT),
			)
		for row in rows:
			if not row.get("content"):
				frappe.log_error(
					title=_("Gönderilmiş belge içeriksiz: {0}").format(row.get("id") or row.get("uuid")),
					message=frappe.as_json({k: v for k, v in row.items() if k != "content"}),
				)
				continue
			yield f"{row.get('id') or row.get('uuid')}.xml", row["content"]
		day += timedelta(days=1)
