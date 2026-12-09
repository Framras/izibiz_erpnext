# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""İzibiz Ayarları: the addresses of İzibiz's test and live servers, shared by every company.

Each company chooses its server (Ortam) and keeps its credentials on Izibiz Company Settings; the
clients ask ``service_urls`` for that server's addresses.
"""

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document

SINGLE = "Izibiz Settings"
COMPANY_SETTINGS = "Izibiz Company Settings"
ENVIRONMENTS = {"Test": "test", "Production": "production"}
# service -> the field suffix holding its address; the SOAP login is on the e-Fatura web service
SERVICES = {"rest": "rest_url", "auth": "soap_url", "einvoice": "soap_url", "earchive": "earchive_url", "edespatch": "despatch_url"}


class IzibizSettings(Document):
	def validate(self) -> None:
		for df in self.meta.get("fields", {"options": "URL"}):
			url = (self.get(df.fieldname) or "").strip().rstrip("/")
			self.set(df.fieldname, url)
			if not url.startswith("https://"):
				frappe.throw(_("{0} https:// ile başlamalı.").format(_(df.label)))

	def on_update(self) -> None:
		# Addresses may have changed; every company's next request logs in again.
		from izibiz_erpnext.izibiz_client import clear_token
		from izibiz_erpnext.izibiz_soap import clear_session

		for company in frappe.get_all(COMPANY_SETTINGS, pluck="name"):
			clear_token(company)
			clear_session(company)


def service_urls(environment: str) -> dict[str, str]:
	"""{service: address} of İzibiz's ``environment`` server ("Test" or "Production")."""
	prefix = ENVIRONMENTS.get(environment)
	if not prefix:
		frappe.throw(_("Bilinmeyen İzibiz ortamı: {0}").format(environment))
	settings = frappe.get_cached_doc(SINGLE)
	meta = frappe.get_meta(SINGLE)
	urls = {}
	for service, suffix in SERVICES.items():
		fieldname = f"{prefix}_{suffix}"
		# a value never saved is the field's default: the server's published address
		urls[service] = (settings.get(fieldname) or meta.get_field(fieldname).default or "").rstrip("/")
	return urls
