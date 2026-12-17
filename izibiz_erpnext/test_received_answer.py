# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

import base64
from datetime import datetime
from unittest.mock import patch

from frappe.tests import UnitTestCase
from lxml import etree

from izibiz_erpnext import izibiz_soap as soap
from izibiz_erpnext.integrator import Izibiz, application_response
from izibiz_erpnext.izibiz_soap import IzibizSoapClient
from izibiz_erpnext.test_izibiz_soap import _schema

INVOICE = "00505698-B7AF-1FE1-9BDD-E8FB76DA18E4"
ANSWER = (
	'<ApplicationResponse xmlns="urn:oasis:names:specification:ubl:schema:xsd:ApplicationResponse-2" '
	'xmlns:cac="urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2" '
	'xmlns:cbc="urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2">'
	"<cbc:ID>2cmqpv1h7u1jw6</cbc:ID><cbc:UUID>6E2C1B0A-0000-4000-8000-000000000001</cbc:UUID>"
	"<cbc:IssueDate>2026-06-24</cbc:IssueDate><cbc:IssueTime>09:15:00</cbc:IssueTime>"
	"<cac:DocumentResponse><cac:Response><cbc:ResponseCode>KABUL</cbc:ResponseCode>"
	"<cbc:Description>Alindi</cbc:Description></cac:Response>"
	f"<cac:DocumentReference><cbc:ID>{INVOICE.lower()}</cbc:ID><cbc:DocumentTypeCode>FATURA</cbc:DocumentTypeCode>"
	"</cac:DocumentReference></cac:DocumentResponse></ApplicationResponse>"
).encode()


class TestInvoiceResponsesRequest(UnitTestCase):
	def test_matches_izibiz_schema(self):
		request = soap.invoice_responses_request("sess-1", INVOICE, "OUT")
		xsd = _schema("einvoice_4.xsd")
		self.assertTrue(xsd.validate(etree.ElementTree(request)), xsd.error_log)
		self.assertEqual(request.findtext("INVOICE_SEARCH_KEY/UUID"), INVOICE)
		self.assertEqual(request.findtext("INVOICE_SEARCH_KEY/DIRECTION"), "OUT")

	def test_parse_documents(self):
		response = etree.fromstring(
			'<ns:GetInvoiceResponseResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl"><DOCUMENT>'
			"<HEADER><RESPONSE_CODE>KABUL</RESPONSE_CODE><DIRECTION>OUT</DIRECTION></HEADER>"
			f"<CONTENT>{base64.b64encode(ANSWER).decode()}</CONTENT></DOCUMENT></ns:GetInvoiceResponseResponse>"
		)
		[document] = soap.parse_invoice_responses(response)
		self.assertEqual(document["response_code"], "KABUL")
		self.assertEqual(document["content"], ANSWER)


class TestReceivedAnswer(UnitTestCase):
	"""KABUL / RED from GetInvoiceStatus; the answer document only when it names the invoice."""

	def _ask(self, status: dict, documents: list[dict]):
		with (
			patch.object(IzibizSoapClient, "for_company", return_value=IzibizSoapClient("C", {}, "u", "p")),
			patch.object(IzibizSoapClient, "invoice_status", return_value=status),
			patch.object(IzibizSoapClient, "invoice_responses", return_value=documents),
		):
			return Izibiz("C").received_answer("e-Fatura", INVOICE)

	def test_answer_with_its_document(self):
		found = self._ask({"response_code": "ACCEPT"}, [{"content": ANSWER}])
		self.assertEqual(found.answer, "KABUL")
		self.assertEqual(found.ettn, "6E2C1B0A-0000-4000-8000-000000000001")
		self.assertEqual(found.number, "2cmqpv1h7u1jw6")
		self.assertEqual(found.answered_on, datetime(2026, 6, 24, 9, 15))
		self.assertEqual(found.description, "Alindi")
		self.assertEqual(found.xml, ANSWER)

	def test_answer_without_a_matching_document(self):
		other = ANSWER.replace(INVOICE.lower().encode(), b"11111111-2222-4333-8444-555555555555")
		found = self._ask({"response_code": "RED", "response_description": "Fiyat"}, [{"content": other}])
		self.assertEqual((found.answer, found.description, found.ettn, found.xml), ("RED", "Fiyat", None, None))

	def test_no_answer(self):
		self.assertIsNone(self._ask({"response_code": None}, []))
		self.assertIsNone(self._ask({"response_code": "WAITING"}, []))

	def test_despatch_is_not_asked_here(self):
		self.assertRaises(NotImplementedError, Izibiz("C").received_answer, "e-İrsaliye", INVOICE)

	def test_application_response_must_name_the_invoice(self):
		self.assertIsNotNone(application_response(ANSWER, INVOICE))
		self.assertIsNone(application_response(ANSWER, "11111111-2222-4333-8444-555555555555"))
		self.assertIsNone(application_response(b"<Invoice/>", INVOICE))
		self.assertIsNone(application_response(b"not xml", INVOICE))


class TestBuyerResponseOnSent(UnitTestCase):
	"""Our sent invoice: the buyer's reason and Uygulama Yanıtı are kept with its status."""

	def _status(self, status: dict, documents: list[dict]):
		with (
			patch.object(IzibizSoapClient, "for_company", return_value=IzibizSoapClient("C", {}, "u", "p")),
			patch.object(IzibizSoapClient, "invoice_status", return_value=status),
			patch.object(IzibizSoapClient, "invoice_responses", return_value=documents) as responses,
		):
			return Izibiz("C").invoice_status("e-Fatura", "TICARIFATURA", INVOICE), responses

	def test_a_rejection_keeps_the_buyers_reason_and_answer(self):
		found, responses = self._status(
			{"gib_status_code": "1300", "gib_status_description": "BAŞARIYLA TAMAMLANDI", "response_code": "RED", "response_description": "Fiyat hatalı"},
			[{"content": ANSWER}],
		)
		self.assertEqual(found.status, "Reddedildi")
		self.assertIn("Fiyat hatalı", found.description)
		self.assertIn("BAŞARIYLA TAMAMLANDI", found.description)
		self.assertEqual(found.response_xml, ANSWER)
		responses.assert_called_once_with(INVOICE, "OUT")  # our invoice's direction

	def test_no_answer_yet_asks_for_none(self):
		found, responses = self._status({"gib_status_code": "1300", "gib_status_description": "BAŞARIYLA TAMAMLANDI"}, [])
		self.assertEqual(found.description, "BAŞARIYLA TAMAMLANDI")
		self.assertIsNone(found.response_xml)
		responses.assert_not_called()
