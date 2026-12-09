# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import add_to_date, now_datetime

from izibiz_erpnext.izibiz_client import clear_token
from izibiz_erpnext.izibiz_soap import SESSION_LIFETIME, IzibizSoapClient, clear_session

COMPANY_SETTINGS = "Izibiz Company Settings"


class IzibizCompanySettings(Document):
	def validate(self) -> None:
		if self.enabled and (not self.username or not self.get_password("password", raise_exception=False)):
			frappe.throw(_("Gönderimi açmak için kullanıcı adı ve şifre gerekli."))

	def on_update(self) -> None:
		# Credentials or the server may have changed; the next request logs in again.
		clear_token(self.name)
		clear_session(self.name)


@frappe.whitelist()
def test_connection(company: str) -> dict[str, str]:
	"""Log in to İzibiz's web service, which sends the invoices, with the stored credentials.

	Sends no document.
	"""
	frappe.has_permission(COMPANY_SETTINGS, "write", doc=company, throw=True)
	clear_session(company)
	IzibizSoapClient.for_company(company).login()
	return {"valid_until": str(add_to_date(now_datetime(), seconds=SESSION_LIFETIME.total_seconds()))}
