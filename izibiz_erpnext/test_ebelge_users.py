# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase

from izibiz_erpnext import ebelge_users
from izibiz_erpnext.testing import party
from izibiz_erpnext.izibiz_soap import IzibizSoapClient
from izibiz_erpnext.testing import PASSWORD, USERNAME

PK = {"unit": "PK", "deleted": None}


class TestIsUser(UnitTestCase):
	def test_live_post_box_label_makes_a_user(self):
		self.assertTrue(ebelge_users.is_user([dict(PK, document_type="INVOICE")], "INVOICE"))

	def test_deleted_or_sender_labels_do_not(self):
		for labels in (
			[],
			[dict(PK, deleted="Y", document_type="INVOICE")],
			[{"unit": "GB", "deleted": None, "document_type": "INVOICE"}],
			[dict(PK, document_type="DESPATCHADVICE")],
		):
			with self.subTest(labels):
				self.assertFalse(ebelge_users.is_user(labels, "INVOICE"))


class TestUpdateFlags(IntegrationTestCase):
	def setUp(self):
		self.company = frappe.db.get_value("Company", {}, "name")
		settings = frappe.get_doc("Izibiz Company Settings", self.company) if frappe.db.exists("Izibiz Company Settings", self.company) else frappe.new_doc("Izibiz Company Settings")
		settings.update(
			{
				"company": self.company,
				"enabled": 1,
				"environment": "Test",
				"username": USERNAME,
				"password": PASSWORD,
			}
		)
		settings.save()
		group = frappe.db.get_value("Customer Group", {"is_group": 0})
		territory = frappe.db.get_value("Territory", {"is_group": 0})
		self.parties = {}
		for name, tax_id, efatura in (
			("_Test eBelge Kayıtlı", "4440000004", 0),
			("_Test eBelge Ayrılmış", "4440000012", 1),
			("_Test eBelge Sorgulanamayan", "4440000020", 1),
			("_Test eBelge İsimsiz", "11111111111", 1),
		):
			self.parties[tax_id] = party(
				{
					"doctype": "Customer",
					"customer_name": name,
					"customer_group": group,
					"territory": territory,
					"is_efatura_user": efatura,
				}
			).insert().name
			# Written directly: a site that checks tax numbers refuses GİB's placeholder 11111111111.
			frappe.db.set_value("Customer", self.parties[tax_id], "tax_id", tax_id)

	def _flags(self, tax_id):
		return frappe.db.get_value("Customer", self.parties[tax_id], ["is_efatura_user", "is_eirsaliye_user"])

	def test_flags_follow_izibiz_and_errors_change_nothing(self):
		asked = []

		def check_user(tax_id, document_type):
			asked.append(tax_id)
			if tax_id == "4440000020":
				frappe.throw("İzibiz'e bağlanılamadı")
			if tax_id == "4440000004":
				return [dict(PK, document_type=document_type)]
			return [dict(PK, deleted="Y", document_type=document_type)]

		with (
			patch.object(IzibizSoapClient, "check_user", side_effect=check_user),
			patch.object(IzibizSoapClient, "for_company", return_value=IzibizSoapClient.__new__(IzibizSoapClient)),
		):
			result = ebelge_users.update_flags(self.company)

		self.assertEqual(self._flags("4440000004"), (1, 1))  # registered for both
		self.assertEqual(self._flags("4440000012"), (0, 0))  # labels deleted: no longer a user
		self.assertEqual(self._flags("4440000020"), (1, 0))  # İzibiz failed: unchanged
		self.assertEqual(self._flags("11111111111"), (1, 0))  # placeholder: never asked
		self.assertNotIn("11111111111", asked)
		self.assertGreaterEqual(result["failed"], 1)

	def test_update_now_needs_permission(self):
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			ebelge_users.update_now(self.company)
