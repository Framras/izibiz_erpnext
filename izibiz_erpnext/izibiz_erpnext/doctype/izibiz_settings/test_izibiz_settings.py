# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe.tests import IntegrationTestCase

from izibiz_erpnext.izibiz_erpnext.doctype.izibiz_settings.izibiz_settings import service_urls


class TestIzibizSettings(IntegrationTestCase):
	def test_is_one_record_for_every_company(self) -> None:
		self.assertTrue(frappe.get_meta("Izibiz Settings").issingle)

	def test_each_server_gives_every_service_an_address(self) -> None:
		for environment in ("Test", "Production"):
			with self.subTest(environment=environment):
				urls = service_urls(environment)
				self.assertEqual(set(urls), {"rest", "auth", "einvoice", "earchive", "edespatch"})
				self.assertTrue(all(url.startswith("https://") and not url.endswith("/") for url in urls.values()))

	def test_a_saved_address_is_used_for_its_server_only(self) -> None:
		settings = frappe.get_single("Izibiz Settings")
		settings.production_earchive_url = "https://earsiv.example.com/"
		settings.save()
		self.assertEqual(service_urls("Production")["earchive"], "https://earsiv.example.com")
		self.assertNotEqual(service_urls("Test")["earchive"], "https://earsiv.example.com")

	def test_plain_http_refused(self) -> None:
		settings = frappe.get_single("Izibiz Settings")
		settings.test_rest_url = "http://apitest.example.com"
		with self.assertRaises(frappe.ValidationError):
			settings.save()

	def test_unknown_server_refused(self) -> None:
		with self.assertRaises(frappe.ValidationError):
			service_urls("Staging")
