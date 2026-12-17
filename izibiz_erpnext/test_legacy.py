"""The old İzibiz e-Belge data goes, only what trebelge holds (izibiz_erpnext.legacy)."""

import os
import uuid
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from izibiz_erpnext import legacy
from izibiz_erpnext.patches import remove_legacy_ebelge, remove_legacy_fields


def ettn() -> str:
	return str(uuid.uuid4()).upper()


class TestLegacy(IntegrationTestCase):
	def test_the_old_doctypes_code_is_gone(self):
		"""Frappe's migrate removes a DocType whose schema file is gone."""
		for doctype in [*legacy.LEGACY, "Izibiz Gelen E-Fatura Satiri", "Izibiz Gelen E-Irsaliye Satiri", "Izibiz Gelen Irsaliye Yaniti Satiri"]:
			folder = frappe.scrub(doctype).replace("-", "_")
			path = frappe.get_app_path("izibiz_erpnext", "izibiz_erpnext", "doctype", folder, f"{folder}.json")
			self.assertFalse(os.path.exists(path), path)

	def test_a_doctype_frappe_removed_is_passed_over(self):
		"""Its table and data stay; the step neither fails nor touches them."""
		with patch.object(legacy.frappe.db, "exists", return_value=None):
			self.assertIsNone(legacy.remove_next(""))

	def test_the_patches_only_record_the_work(self):
		with patch("trebelge.background.add") as add:
			remove_legacy_ebelge.execute()
			remove_legacy_fields.execute()
		self.assertEqual([c.args[0] for c in add.call_args_list], [legacy.WORK, legacy.FIELDS_WORK])


class TestLegacyFields(IntegrationTestCase):
	"""The old fields go only when trebelge holds every ETTN they carry. A stand-in field (po_no) carries
	the ETTN here: removing a real column would commit the test."""

	def setUp(self):
		self.invoice = frappe.get_all("Sales Invoice", limit=1, pluck="name")
		if not self.invoice:
			self.skipTest("no Sales Invoice on this site")
		self.invoice = self.invoice[0]
		self.value = ettn()
		frappe.db.set_value("Sales Invoice", self.invoice, "po_no", self.value, update_modified=False)
		exists = frappe.db.exists
		self.patches = [
			patch.dict(legacy.FIELDS, {"Sales Invoice": ("remarks", "po_no")}, clear=True),
			patch.object(legacy.frappe.db, "exists", side_effect=lambda dt, *a, **k: True if dt == "Custom Field" else exists(dt, *a, **k)),
		]
		for p in self.patches:
			p.start()
			self.addCleanup(p.stop)

	def test_an_ettn_trebelge_does_not_hold_keeps_the_fields(self):
		with patch.object(legacy.frappe, "delete_doc") as deleted, patch.object(legacy.frappe, "log_error") as logged:
			self.assertFalse(legacy.remove_fields_of("Sales Invoice"))
		deleted.assert_not_called()
		self.assertIn(self.invoice, logged.call_args.kwargs["message"])

	def test_fields_go_when_every_ettn_is_held(self):
		for name in frappe.get_all("Sales Invoice", filters={"po_no": ["is", "set"], "name": ["!=", self.invoice]}, pluck="name"):
			frappe.db.set_value("Sales Invoice", name, "po_no", None, update_modified=False)
		record = frappe.get_doc({"doctype": legacy.SENT, "ettn": self.value.lower()})
		record.name = self.value
		record.db_insert()
		with patch.object(legacy.frappe, "delete_doc") as deleted:
			self.assertTrue(legacy.remove_fields_of("Sales Invoice"))
		self.assertEqual([c.args[1] for c in deleted.call_args_list], ["Sales Invoice-remarks", "Sales Invoice-po_no"])

	def test_the_step_goes_through_every_document_type(self):
		with patch.object(legacy, "remove_fields_of") as removed:
			self.assertEqual(legacy.remove_fields(""), "Sales Invoice")
			self.assertIsNone(legacy.remove_fields("Sales Invoice"))
		removed.assert_called_once_with("Sales Invoice")
