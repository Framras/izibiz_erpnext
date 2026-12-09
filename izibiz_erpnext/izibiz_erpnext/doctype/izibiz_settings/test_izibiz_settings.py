# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.tests import IntegrationTestCase

from izibiz_erpnext.izibiz_erpnext.doctype.izibiz_settings.izibiz_settings import SERVICES, service_urls


def fill(environment: str = "test", base: str = "https://test.example.com") -> None:
	"""Example addresses for every service of an environment (tests only)."""
	settings = frappe.get_single("Izibiz Settings")
	for service, suffix in SERVICES.items():
		settings.set(f"{environment}_{suffix}", f"{base}/{service}")
	settings.save()


class TestIzibizSettings(IntegrationTestCase):
	def test_is_one_record_for_every_company(self) -> None:
		self.assertTrue(frappe.get_meta("Izibiz Settings").issingle)

	def test_address_defaults_are_full_https_addresses(self) -> None:
		"""A default is only the field's first content: a full https address, without a trailing /."""
		for df in frappe.get_meta("Izibiz Settings").fields:
			if df.options == "URL" and df.default:
				with self.subTest(field=df.fieldname):
					self.assertTrue(df.default.startswith("https://") and not df.default.endswith("/"))

	def test_missing_address_is_reported(self) -> None:
		fill()
		settings = frappe.get_single("Izibiz Settings")
		settings.test_despatch_url = None
		settings.save()
		with self.assertRaisesRegex(frappe.ValidationError, "e-İrsaliye"):
			service_urls("Test")

	def test_each_environment_uses_its_own_addresses(self) -> None:
		fill("test", "https://test.example.com")
		fill("production", "https://canli.example.com")
		self.assertEqual(service_urls("Production")["earchive"], "https://canli.example.com/earchive")
		self.assertEqual(service_urls("Test")["einvoice"], "https://test.example.com/einvoice")

	def test_plain_http_refused(self) -> None:
		settings = frappe.get_single("Izibiz Settings")
		settings.test_rest_url = "http://apitest.example.com"
		with self.assertRaises(frappe.ValidationError):
			settings.save()

	def test_unknown_server_refused(self) -> None:
		with self.assertRaises(frappe.ValidationError):
			service_urls("Staging")

	def test_never_saved_settings_give_the_default_addresses(self) -> None:
		"""As on a site that never saved İzibiz Ayarları: the record's fields hold their defaults."""
		frappe.db.delete("Singles", {"doctype": "Izibiz Settings"})
		frappe.clear_document_cache("Izibiz Settings", "Izibiz Settings")
		meta = frappe.get_meta("Izibiz Settings")
		urls = service_urls("Production")
		self.assertEqual(urls["einvoice"], meta.get_field("production_einvoice_url").default)
		self.assertTrue(urls["einvoice"].endswith("/EInvoiceWS"))
