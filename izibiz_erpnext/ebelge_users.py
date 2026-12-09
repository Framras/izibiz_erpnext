# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""Keep the Customers' and Suppliers' e-Fatura / e-İrsaliye user flags current from İzibiz.

The flags ("is_efatura_user", "is_eirsaliye_user", trebelge custom fields) decide whether an
invoice goes as e-Fatura or e-Arşiv and where an e-İrsaliye is sent. A nightly job (or
"e-Belge Kullanıcılarını Güncelle" on Izibiz Company Settings) asks İzibiz for each party's GİB labels
(CheckUser, once for INVOICE and once for DESPATCHADVICE): a party with a live post-box (PK)
label is a user. Only the parties' own tax ids are asked, never the whole GİB list (over a
million users). trebelge's reader of GİB's user-list file (``trebelge.api``) sets the same
flags and stays as the integrator-independent alternative.

A party İzibiz cannot answer for keeps its flags; an error never clears them.
"""

from __future__ import annotations

import frappe
from frappe import _

from izibiz_erpnext.izibiz_soap import IzibizSoapClient
from izibiz_erpnext.receiving import SETTINGS_DOCTYPE

PARTY_TYPES = ("Customer", "Supplier")
DOCUMENT_FLAGS = {"INVOICE": "is_efatura_user", "DESPATCHADVICE": "is_eirsaliye_user"}
# GİB's placeholder buyers are never users.
PLACEHOLDER_TAX_IDS = ("11111111111", "2222222222", "5555555555")


@frappe.whitelist(methods=["POST"])
def update_now(company: str) -> None:
	"""Update every party's flags now with this company's İzibiz account; runs on a worker."""
	frappe.has_permission(SETTINGS_DOCTYPE, "write", doc=company, throw=True)
	if not frappe.db.get_value(SETTINGS_DOCTYPE, company, "enabled"):
		frappe.throw(_("{0} için İzibiz bağlantısı kapalı.").format(company))
	_enqueue(company)


def update_all() -> None:
	"""Scheduled: update the flags once, with the first company that has İzibiz enabled."""
	company = frappe.db.get_value(SETTINGS_DOCTYPE, {"enabled": 1}, "name", order_by="name")
	if company:
		_enqueue(company)


def _enqueue(company: str) -> None:
	frappe.enqueue(
		"izibiz_erpnext.ebelge_users.update_flags",
		queue="long",
		company=company,
		job_id="izibiz_ebelge_users",
		deduplicate=True,
		enqueue_after_commit=True,
	)


def is_user(labels: list[dict], document_type: str) -> bool:
	"""A live (not deleted) post-box (PK) label for ``document_type``."""
	return any(
		(label.get("unit") or "PK") == "PK"
		and (label.get("deleted") or "").upper() != "Y"
		and (label.get("document_type") or document_type) == document_type
		for label in labels
	)


def update_flags(company: str) -> dict[str, int]:
	"""Ask İzibiz about every enabled party with a tax id; returns counts (changed, failed)."""
	client = IzibizSoapClient.for_company(company)
	changed = failed = 0
	for party_type in PARTY_TYPES:
		for party in frappe.get_all(
			party_type,
			filters={"disabled": 0, "tax_id": ["is", "set"]},
			fields=["name", "tax_id", *DOCUMENT_FLAGS.values()],
		):
			tax_id = (party.tax_id or "").strip()
			if not tax_id.isdigit() or len(tax_id) not in (10, 11) or tax_id in PLACEHOLDER_TAX_IDS:
				continue
			try:
				flags = {
					flag: int(is_user(client.check_user(tax_id, document_type), document_type))
					for document_type, flag in DOCUMENT_FLAGS.items()
				}
			except Exception:
				failed += 1
				frappe.log_error(title=_("e-Belge kullanıcı sorgusu: {0} {1}").format(party_type, party.name))
				continue
			updates = {flag: value for flag, value in flags.items() if int(party.get(flag) or 0) != value}
			if updates:
				frappe.db.set_value(party_type, party.name, updates)
				changed += 1
	return {"changed": changed, "failed": failed}
