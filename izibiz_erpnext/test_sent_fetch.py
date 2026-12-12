# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""What the company sent, taken from İzibiz by day for trebelge's matching (izibiz_erpnext.sent_fetch)."""

import datetime
from unittest.mock import MagicMock, patch

from frappe.tests import UnitTestCase
from lxml import etree

from izibiz_erpnext import izibiz_soap as soap
from izibiz_erpnext import sent_fetch
from izibiz_erpnext.integrator import Izibiz
from izibiz_erpnext.test_izibiz_soap import _schema


class TestSentFetch(UnitTestCase):
	def fetch(self, days, document_type="e-Fatura"):
		client, asked = MagicMock(), []

		def listed(day, direction):
			asked.append((day, direction))
			return days.get(day, [])

		client.incoming_invoices.side_effect = listed
		client.incoming_despatches.side_effect = listed
		with (
			patch.object(sent_fetch.IzibizSoapClient, "for_company", return_value=client),
			patch.object(sent_fetch.frappe, "log_error") as log,
		):
			files = list(sent_fetch.fetch_sent("Şirket", document_type, datetime.date(2026, 12, 1), datetime.date(2026, 12, 3)))
		return files, asked, log, client

	def test_each_day_of_the_period_outgoing_with_content(self):
		day = datetime.date(2026, 12, 2)
		files, asked, log, _client = self.fetch(
			{day: [{"id": "ABC2026000000001", "uuid": "U1", "content": b"<x/>"}, {"id": "ABC2026000000002", "uuid": "U2", "content": None}]}
		)
		self.assertEqual(files, [("ABC2026000000001.xml", b"<x/>")])
		self.assertEqual([d for d, _ in asked], [datetime.date(2026, 12, d) for d in (1, 2, 3)])
		self.assertEqual({direction for _, direction in asked}, {"OUT"})
		log.assert_called_once()  # the one without content

	def test_a_full_day_is_logged_as_possibly_incomplete(self):
		day = datetime.date(2026, 12, 1)
		rows = [{"id": f"N{i}", "uuid": f"U{i}", "content": b"<x/>"} for i in range(soap.INCOMING_LIMIT)]
		files, _asked, log, _client = self.fetch({day: rows})
		self.assertEqual(len(files), soap.INCOMING_LIMIT)
		self.assertIn("eksik", log.call_args.kwargs["title"])

	def test_despatches_use_the_despatch_call(self):
		_files, _asked, _log, client = self.fetch({}, "e-İrsaliye")
		self.assertEqual(client.incoming_despatches.call_count, 3)
		client.incoming_invoices.assert_not_called()

	def test_the_integrator_offers_invoices_and_despatches(self):
		self.assertEqual(Izibiz.sent_types, ("e-Fatura", "e-İrsaliye"))


class TestOutgoingRequests(UnitTestCase):
	def assertValid(self, schema, request):
		xsd = _schema(schema)
		self.assertTrue(xsd.validate(etree.ElementTree(request)), xsd.error_log)

	def test_direction_out(self):
		day = datetime.date(2026, 12, 1)
		for schema, request in (
			("einvoice_4.xsd", soap.incoming_invoices_request("sess-1", day=day, direction="OUT")),
			("edespatch_2.xsd", soap.incoming_despatches_request("sess-1", day=day, direction="OUT")),
		):
			self.assertValid(schema, request)
			self.assertEqual(request.findtext(".//DIRECTION"), "OUT")
			self.assertEqual(request.findtext(".//READ_INCLUDED"), "true")

	def test_incoming_stays_in(self):
		self.assertEqual(soap.incoming_invoices_request("sess-1").findtext(".//DIRECTION"), "IN")
