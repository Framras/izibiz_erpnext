"""The old İzibiz e-Belge records go, only those trebelge holds (izibiz_erpnext.legacy)."""

import uuid
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from izibiz_erpnext import legacy
from izibiz_erpnext.patches import remove_legacy_ebelge


def ettn() -> str:
	return str(uuid.uuid4()).upper()


def old(doctype: str, value: str, **values) -> str:
	doc = frappe.get_doc({"doctype": doctype, "uuid": value, **values})
	doc.name = f"TEST-{value[:8]}"
	doc.db_insert()
	return doc.name


def held(doctype: str, field: str, value: str) -> str:
	doc = frappe.get_doc({"doctype": doctype, field: value})
	doc.name = value
	doc.db_insert()
	return doc.name


class TestLegacy(IntegrationTestCase):
	def setUp(self):
		for doctype in legacy.LEGACY:
			frappe.db.delete(doctype)

	def test_a_record_trebelge_holds_goes_and_leaves_a_note(self):
		value = ettn()
		name = old("Izibiz Gelen E-Fatura", value, purchase_invoice="PINV-ESKI-1")
		record = held(legacy.RECEIVED, "uuid", value)

		self.assertTrue(legacy.remove("Izibiz Gelen E-Fatura", name))

		self.assertFalse(frappe.db.exists("Izibiz Gelen E-Fatura", name))
		note = frappe.get_all("Comment", filters={"reference_doctype": legacy.RECEIVED, "reference_name": record}, pluck="content")
		self.assertTrue(any(name in n and "PINV-ESKI-1" in n for n in note))

	def test_a_record_trebelge_does_not_hold_stays(self):
		name = old("Izibiz E-Belge", ettn())
		with patch.object(legacy.frappe, "log_error") as logged:
			self.assertFalse(legacy.remove("Izibiz E-Belge", name))
		self.assertTrue(frappe.db.exists("Izibiz E-Belge", name))
		logged.assert_called_once()

	def test_the_step_goes_one_record_at_a_time_through_every_doctype(self):
		kept, gone = ettn(), ettn()
		first = old("Izibiz Gelen E-Irsaliye", kept)  # not held: stays
		second = old("Izibiz E-Belge", gone)
		held(legacy.SENT, "ettn", gone)

		with patch.object(legacy.frappe, "log_error"):
			cursor = legacy.remove_next("")
			self.assertEqual(cursor, f"Izibiz Gelen E-Irsaliye\t{first}")
			cursor = legacy.remove_next(cursor)
			self.assertEqual(cursor, f"Izibiz E-Belge\t{second}")
			self.assertIsNone(legacy.remove_next(cursor))

		self.assertTrue(frappe.db.exists("Izibiz Gelen E-Irsaliye", first))
		self.assertFalse(frappe.db.exists("Izibiz E-Belge", second))

	def test_the_patch_only_records_the_work(self):
		with patch("trebelge.background.add") as add:
			remove_legacy_ebelge.execute()
		add.assert_called_once_with(legacy.WORK)
