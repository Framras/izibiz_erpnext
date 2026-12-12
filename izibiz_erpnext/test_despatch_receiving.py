# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""İzibiz's part in receiving e-İrsaliye and İrsaliye Yanıtı: listing, handing each to trebelge,
marking. What trebelge does with them is tested in trebelge.tests.test_received_despatch."""

from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests import UnitTestCase

from izibiz_erpnext import despatch_receiving, receipt_receiving
from izibiz_erpnext.izibiz_soap import IzibizSoapClient
from izibiz_erpnext.integrator import Izibiz


def _row(uuid: str, content: bytes | None = b"<DespatchAdvice/>") -> dict:
	return {
		"id": "EIR2026000000001",
		"uuid": uuid,
		"sender": "1234567890",
		"profileid": "TEMELIRSALIYE",
		"issue_date": "2026-11-28",
		"actual_shipment_date": "2026-11-28",
		"despatch_advice_uuid": "D-UUID",
		"despatch_advice_id": "EIR2026000000001",
		"cdate": "2026-11-28T09:00:00",
		"content": content,
	}


class TransportCase(UnitTestCase):
	receiving = despatch_receiving
	listing, marking, store = "incoming_despatches", "mark_despatches_received", "trebelge.received.store_despatch"

	def setUp(self):
		# Marking at İzibiz runs after commit; tests never commit, so nothing may stay queued.
		self.addCleanup(frappe.db.after_commit.reset)

	def _fetch(self, rows, held=()):
		with (
			patch.object(IzibizSoapClient, "for_company", return_value=IzibizSoapClient.__new__(IzibizSoapClient)),
			patch.object(IzibizSoapClient, self.listing, return_value=rows),
			patch.object(IzibizSoapClient, self.marking) as mark,
			patch.object(self.receiving, "is_stored", side_effect=lambda uuid: uuid in held),
			patch(self.store) as store,
			patch.object(frappe, "log_error"),
		):
			self.receiving.fetch_incoming("ABC Ltd.")
			mark.assert_not_called()  # not before the records are committed
			frappe.db.after_commit.run()
		return store, mark


class TestDespatchTransport(TransportCase):
	def test_each_listed_document_goes_to_trebelge_and_is_marked_after_commit(self):
		store, mark = self._fetch([_row("U1")])
		company, integrator, xml, listed = store.call_args.args
		self.assertEqual((company, integrator, xml), ("ABC Ltd.", "izibiz", b"<DespatchAdvice/>"))
		self.assertEqual((listed["uuid"], listed["number"], listed["despatch_date"]), ("U1", "EIR2026000000001", "2026-11-28"))
		mark.assert_called_once_with(["U1"])

	def test_a_kept_document_is_not_stored_again_but_marked(self):
		store, mark = self._fetch([_row("U1")], held={"U1"})
		store.assert_not_called()
		mark.assert_called_once_with(["U1"])

	def test_a_document_without_content_is_left_unmarked(self):
		store, mark = self._fetch([_row("U1", content=None)])
		store.assert_not_called()
		mark.assert_not_called()


class TestReceiptTransport(TestDespatchTransport):
	receiving = receipt_receiving
	listing, marking, store = "incoming_receipts", "mark_receipts_received", "trebelge.received.store_receipt"

	def test_each_listed_document_goes_to_trebelge_and_is_marked_after_commit(self):
		store, mark = self._fetch([_row("U1")])
		_company, integrator, _xml, listed = store.call_args.args
		self.assertEqual((integrator, listed["despatch_uuid"], listed["despatch_number"]), ("izibiz", "D-UUID", "EIR2026000000001"))
		mark.assert_called_once_with(["U1"])


class TestFacade(UnitTestCase):
	def test_fetch_incoming_per_type(self):
		for document_type, module in (("e-İrsaliye", despatch_receiving), ("İrsaliye Yanıtı", receipt_receiving)):
			with patch.object(module, "enqueue_fetch") as enqueue:
				Izibiz("ABC Ltd.").fetch_incoming(document_type)
			enqueue.assert_called_once_with("ABC Ltd.")
		with self.assertRaises(NotImplementedError):
			Izibiz("ABC Ltd.").fetch_incoming("e-Arşiv")

	def test_receipt_advice_is_sent_numbered_by_izibiz(self):
		from trebelge.integrators import Outgoing

		outgoing = Outgoing("İrsaliye Yanıtı", "TEMELIRSALIYE", b"<x/>", "R-UUID", "IRY2026000000000", "IRY", "1", "urn:gb", "2", None)
		client = IzibizSoapClient.__new__(IzibizSoapClient)
		with (
			patch.object(frappe.db, "get_value", return_value=1),
			patch.object(IzibizSoapClient, "for_company", return_value=client),
			patch.object(IzibizSoapClient, "send_receipt", return_value="IRY2026000000003") as send,
		):
			self.assertEqual(Izibiz("ABC Ltd.").send_receipt_advice(outgoing), "IRY2026000000003")
		send.assert_called_once_with(b"<x/>", "R-UUID", "IRY2026000000000", "IRY", sender_vkn="1", sender_alias="urn:gb", receiver_vkn="2")
