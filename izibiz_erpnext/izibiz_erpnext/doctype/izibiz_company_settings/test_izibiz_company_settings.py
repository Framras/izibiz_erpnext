# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase
from izibiz_erpnext.testing import PASSWORD, USERNAME

MODULE = "izibiz_erpnext.izibiz_erpnext.doctype.izibiz_company_settings.izibiz_company_settings"


def _settings(**values: object) -> frappe.model.document.Document:
	doc = frappe.new_doc("Izibiz Company Settings")
	doc.update({"company": "Test Co", "environment": "Test", **values})
	return doc


class TestIzibizCompanySettingsValidation(UnitTestCase):
	def test_server_addresses_are_not_per_company(self) -> None:
		meta = frappe.get_meta("Izibiz Company Settings")
		self.assertFalse(meta.has_field("base_url") or meta.has_field("soap_url"))

	def test_enabling_needs_credentials(self) -> None:
		with self.assertRaises(frappe.ValidationError):
			_settings(enabled=1).validate()

	def test_enabled_with_credentials_passes(self) -> None:
		_settings(enabled=1, username=USERNAME, password=PASSWORD).validate()


class TestConnectionEndpoint(UnitTestCase):
	def test_needs_write_permission(self) -> None:
		from izibiz_erpnext.izibiz_erpnext.doctype.izibiz_company_settings.izibiz_company_settings import (
			test_connection,
		)

		with patch(f"{MODULE}.frappe.has_permission", side_effect=frappe.PermissionError):
			with self.assertRaises(frappe.PermissionError):
				test_connection("Test Co")
