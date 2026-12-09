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

	def test_no_address_is_written_in_the_app(self) -> None:
		"""Addresses are entered in İzibiz Ayarları; no field carries one as its default."""
		for df in frappe.get_meta("Izibiz Settings").fields:
			with self.subTest(field=df.fieldname):
				self.assertNotIn("://", df.default or "")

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
