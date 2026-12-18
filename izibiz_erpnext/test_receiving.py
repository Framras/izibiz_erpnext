# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

import uuid as uuidlib
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase, UnitTestCase
from trebelge.codelists import sync_gib_code_lists
from trebelge.gib_validation import GIB_DIR

from izibiz_erpnext import receiving
from izibiz_erpnext.testing import party
from izibiz_erpnext.izibiz_soap import IzibizSoapClient
from izibiz_erpnext.testing import PASSWORD, USERNAME

SAMPLE = (GIB_DIR / "samples" / "TicariFaturaOrnegi.xml").read_bytes()
SAMPLE_UUID = b"F47AC10B-58CC-4372-A567-0E02B2C3D479"
SENDER_VKN = "1288331521"  # supplier VKN in GİB's sample


def _listed(content: bytes | None = SAMPLE) -> dict:
	"""One invoice as IzibizSoapClient.incoming_invoices lists it, with a fresh UUID."""
	uuid = str(uuidlib.uuid4()).upper()
	return {
		"id": "GIB2009000000011",
		"uuid": uuid,
		"sender": SENDER_VKN,
		"supplier": "AAA Anonim Şirketi",
		"issue_date": "2009-01-05+02:00",
		"payable_amount": "29755.47",
		"currency": "TRY",
		"profileid": "TICARIFATURA",
		"invoice_type_code": "SATIS",
		"cdate": "2026-11-27T10:15:00.000+03:00",
		"content": content.replace(SAMPLE_UUID, uuid.encode()) if content else None,
	}


class ReceivingCase(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		sync_gib_code_lists()  # the sample uses unit codes from GİB's full list
		cls.company = frappe.get_all("Company", pluck="name", limit=1)[0]
		if frappe.db.exists("Izibiz Company Settings", cls.company):
			settings = frappe.get_doc("Izibiz Company Settings", cls.company)
		else:
			settings = frappe.new_doc("Izibiz Company Settings")
		settings.update(
			{
				"company": cls.company,
				"enabled": 1,
				"environment": "Test",
				"username": USERNAME,
				"password": PASSWORD,
			}
		)
		settings.save()
		cls.supplier = frappe.db.get_value("Supplier", {"tax_id": SENDER_VKN}, "name") or (
			party(
				{
					"doctype": "Supplier",
					"supplier_name": "_Test eBelge Gönderen",
					"supplier_group": frappe.get_all("Supplier Group", filters={"is_group": 0}, pluck="name", limit=1)[0],
				}
			)
			.insert()
			.name
		)
		# The sample's VKN has no valid check digit: a site that checks it would refuse the form's value.
		frappe.db.set_value("Supplier", cls.supplier, "tax_id", SENDER_VKN)

	def setUp(self):
		# Marking at İzibiz runs after commit; tests never commit, so nothing may stay queued.
		self.addCleanup(frappe.db.after_commit.reset)

	def _fetch(self, *rows):
		with (
			patch.object(IzibizSoapClient, "incoming_invoices", return_value=list(rows)),
			patch.object(IzibizSoapClient, "mark_received") as mark,
		):
			receiving.fetch_incoming(self.company)
			mark.assert_not_called()  # not before the records are committed
			frappe.db.after_commit.run()
		return mark


class TestReceiving(ReceivingCase):
	def test_incoming_invoice_is_stored_read_and_marked(self):
		row = _listed()
		mark = self._fetch(row)

		doc = frappe.get_doc(receiving.DOCTYPE, {"uuid": row["uuid"]})
		self.assertEqual((doc.status, doc.invoice_number, doc.company), ("Alındı", "GIB2009000000011", self.company))
		self.assertEqual((doc.doctype, doc.integrator), ("TR GIB Gelen e-Belge", "izibiz"))  # kept by trebelge
		self.assertEqual((doc.supplier, str(doc.issue_date), doc.payable_amount), (self.supplier, "2009-01-05", 29755.47))
		self.assertEqual(doc.ubl_invoice, row["uuid"])
		self.assertEqual(str(doc.received_on), "2026-11-27 10:15:00")  # İzibiz's arrival time
		self.assertEqual(frappe.db.get_value("UBL TR Invoice", row["uuid"], "profileid"), "TICARIFATURA")
		self.assertTrue(frappe.db.exists("File", {"attached_to_doctype": receiving.DOCTYPE, "attached_to_name": doc.name}))
		mark.assert_called_once_with([row["uuid"]])

	def test_invoice_listed_again_is_not_stored_twice(self):
		row = _listed()
		self._fetch(row)
		count = frappe.db.count(receiving.DOCTYPE)

		mark = self._fetch(row)

		self.assertEqual(frappe.db.count(receiving.DOCTYPE), count)
		mark.assert_called_once_with([row["uuid"]])

	def test_unreadable_invoice_is_kept_with_its_xml(self):
		row = _listed()
		row["content"] = row["content"].replace(b"<cbc:ProfileID>", b"<cbc:Broken>", 1)
		mark = self._fetch(row)

		doc = frappe.get_doc(receiving.DOCTYPE, {"uuid": row["uuid"]})
		self.assertEqual(doc.status, "Okunamadı")
		self.assertTrue(doc.error)
		self.assertFalse(doc.ubl_invoice)
		self.assertFalse(frappe.db.exists("UBL TR Invoice", row["uuid"]))
		self.assertTrue(frappe.db.exists("File", {"attached_to_doctype": receiving.DOCTYPE, "attached_to_name": doc.name}))
		mark.assert_called_once_with([row["uuid"]])

	def test_long_sender_name_is_kept(self):
		row = _listed()
		row["supplier"] = "Uzun Unvanlı Tedarikçi " * 10
		self._fetch(row)
		self.assertEqual(
			frappe.db.get_value(receiving.DOCTYPE, {"uuid": row["uuid"]}, "supplier_name").strip(), row["supplier"].strip()
		)

	def test_invoice_that_cannot_be_stored_does_not_hold_up_the_others(self):
		bad, good = _listed(), _listed()
		bad["issue_date"] = "not a date"
		mark = self._fetch(bad, good)

		self.assertFalse(frappe.db.exists(receiving.DOCTYPE, {"uuid": bad["uuid"]}))
		self.assertTrue(frappe.db.exists(receiving.DOCTYPE, {"uuid": good["uuid"]}))
		mark.assert_called_once_with([good["uuid"]])

	def test_invoice_without_content_is_left_unmarked(self):
		row = _listed(content=None)
		mark = self._fetch(row)

		self.assertFalse(frappe.db.exists(receiving.DOCTYPE, {"uuid": row["uuid"]}))
		mark.assert_not_called()


class TestFetchPages(UnitTestCase):
	"""İzibiz: call again while a full page (100) comes back."""

	def _run(self, counts):
		from unittest.mock import MagicMock

		fetch = MagicMock(side_effect=counts)
		with patch.object(receiving.frappe.db, "commit") as commit:
			listed = receiving.fetch_pages(fetch, "Company")
		return fetch.call_count, commit.call_count, listed

	def test_stops_after_a_partial_page(self):
		self.assertEqual(self._run([100, 100, 7]), (3, 2, 207))

	def test_single_partial_page(self):
		self.assertEqual(self._run([3]), (1, 0, 3))

	def test_page_that_stays_full_is_capped(self):
		calls, _commits, _listed = self._run([100] * 50)
		self.assertEqual(calls, receiving.MAX_PAGES)
