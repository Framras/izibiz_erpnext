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
# service -> the field suffix holding its full address, as İzibiz gives it
SERVICES = {"rest": "rest_url", "auth": "auth_url", "einvoice": "einvoice_url", "earchive": "earchive_url", "edespatch": "despatch_url"}


class IzibizSettings(Document):
	def validate(self) -> None:
		for df in self.meta.get("fields", {"options": "URL"}):
			url = (self.get(df.fieldname) or "").strip().rstrip("/")
			self.set(df.fieldname, url or None)
			if url and not url.startswith("https://"):
				frappe.throw(_("{0} https:// ile başlamalı.").format(_(df.label)))

	def on_update(self) -> None:
		# Addresses may have changed; every company's next request logs in again.
		from izibiz_erpnext.izibiz_client import clear_token
		from izibiz_erpnext.izibiz_soap import clear_session

		for company in frappe.get_all(COMPANY_SETTINGS, pluck="name"):
			clear_token(company)
			clear_session(company)


def service_urls(environment: str) -> dict[str, str]:
	"""{service: address} of İzibiz's ``environment`` server ("Test" or "Production"), as entered in
	İzibiz Ayarları: the field's content only (its default is the published address)."""
	prefix = ENVIRONMENTS.get(environment)
	if not prefix:
		frappe.throw(_("Bilinmeyen İzibiz ortamı: {0}").format(environment))
	settings = frappe.get_cached_doc(SINGLE)
	urls = {service: (settings.get(f"{prefix}_{suffix}") or "").rstrip("/") for service, suffix in SERVICES.items()}
	missing = [frappe.get_meta(SINGLE).get_label(f"{prefix}_{SERVICES[service]}") for service, url in urls.items() if not url]
	if missing:
		frappe.throw(
			_("İzibiz Ayarları'nda {0} ortamı için adres girilmemiş: {1}").format(environment, ", ".join(missing)),
			title=_("İzibiz"),
		)
	return urls
