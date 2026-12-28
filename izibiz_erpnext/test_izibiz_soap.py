# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

import base64
import io
import zipfile
from functools import cache
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests import UnitTestCase
from lxml import etree

from izibiz_erpnext import izibiz_soap as soap
from izibiz_erpnext.testing import PASSWORD, USERNAME

MODULE = "izibiz_erpnext.izibiz_soap"
SCHEMAS = Path(soap.__file__).parent / "soap"
UBL = b'<?xml version="1.0" encoding="UTF-8"?><Invoice xmlns="urn:oasis:names:specification:ubl:schema:xsd:Invoice-2"/>'
UUID = "DB35236C-7871-4F87-BC5D-51C120B6D90C"


@cache
def _schema(name: str) -> etree.XMLSchema:
	return etree.XMLSchema(etree.parse(str(SCHEMAS / name)))


def _envelope(body: str) -> MagicMock:
	response = MagicMock()
	response.status_code = 200
	response.content = (
		'<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/"><soapenv:Body>'
		f"{body}</soapenv:Body></soapenv:Envelope>"
	).encode()
	return response


LOGIN_OK = _envelope('<ns:LoginResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl"><SESSION_ID>sess-1</SESSION_ID></ns:LoginResponse>')
SEND_OK = _envelope(
	'<ns:SendInvoiceResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl">'
	"<REQUEST_RETURN><INTL_TXN_ID>1</INTL_TXN_ID><RETURN_CODE>0</RETURN_CODE></REQUEST_RETURN>"
	"<INVOICE_ID>ABC2026000000007</INVOICE_ID></ns:SendInvoiceResponse>"
)
SEND_ERROR = _envelope(
	'<ns:SendInvoiceResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl"><ERROR_TYPE><INTL_TXN_ID>1</INTL_TXN_ID>'
	"<ERROR_CODE>10002</ERROR_CODE><ERROR_SHORT_DES>Geçersiz oturum</ERROR_SHORT_DES></ERROR_TYPE>"
	"</ns:SendInvoiceResponse>"
)


class TestRequestsMatchIzibizSchema(UnitTestCase):
	def assertValid(self, schema: str, request: etree._Element) -> None:
		xsd = _schema(schema)
		self.assertTrue(xsd.validate(etree.ElementTree(request)), xsd.error_log)

	def test_login_and_logout(self):
		self.assertValid("auth_2.xsd", soap.login_request(USERNAME, PASSWORD))
		self.assertValid("auth_2.xsd", soap.logout_request("sess-1"))

	def test_send_invoice(self):
		request = soap.send_invoice_request(
			"sess-1", UBL, UUID, "TSK2026000000001", "ABC", sender_vkn="1234567890", sender_alias="urn:mail:gb",
			receiver_vkn="9876543210", receiver_alias="urn:mail:pk",
		)
		self.assertValid("einvoice_4.xsd", request)
		self.assertEqual(request.findtext("SERI_PREFIX"), "ABC")
		self.assertEqual(request.find("INVOICE").get("UUID"), UUID)
		self.assertEqual(base64.b64decode(request.findtext("INVOICE/CONTENT")), UBL)

	def test_series_prefix_must_be_three_characters(self):
		request = soap.send_invoice_request("sess-1", UBL, UUID, "TSK2026000000001", "FI", sender_vkn="1234567890")
		self.assertFalse(_schema("einvoice_4.xsd").validate(etree.ElementTree(request)))

	def test_invoice_status(self):
		self.assertValid("einvoice_4.xsd", soap.invoice_status_request("sess-1", UUID))

	def test_archive_invoice(self):
		request = soap.archive_invoice_request("sess-1", UBL, "EAR", emails=["a@example.com"])
		self.assertValid("earchive_5.xsd", request)
		self.assertEqual(request.findtext(".//EARSIV_EMAIL_FLAG"), "Y")
		self.assertEqual(base64.b64decode(request.findtext(".//INVOICE_CONTENT")), UBL)

	def test_incoming_invoices(self):
		request = soap.incoming_invoices_request("sess-1", limit=500)
		self.assertValid("einvoice_4.xsd", request)
		key = request.find("INVOICE_SEARCH_KEY")
		self.assertEqual(
			(key.findtext("LIMIT"), key.findtext("READ_INCLUDED"), key.findtext("DIRECTION")), ("100", "false", "IN")
		)

	def test_mark_received(self):
		request = soap.mark_invoices_request("sess-1", [UUID])
		self.assertValid("einvoice_4.xsd", request)
		self.assertEqual(request.find("MARK").get("value"), "READ")
		self.assertEqual(request.find("MARK/INVOICE").get("UUID"), UUID)

	def test_send_despatch(self):
		request = soap.send_despatch_request(
			"sess-1", UBL, UUID, "IRS2026000000001", "IRS", sender_vkn="1234567890",
			sender_alias="urn:mail:irsaliyegb", receiver_vkn="9876543210",
		)
		self.assertValid("edespatch_2.xsd", request)
		self.assertEqual((request.findtext("ID_ASSIGN_FLAG"), request.findtext("ID_ASSIGN_PREFIX")), ("true", "IRS"))
		self.assertEqual(request.find("DESPATCHADVICE").get("UUID"), UUID)
		self.assertEqual(base64.b64decode(request.findtext("DESPATCHADVICE/CONTENT")), UBL)

	def test_incoming_of_one_day_includes_those_already_received(self):
		import datetime

		day = datetime.date(2026, 12, 1)
		request = soap.incoming_invoices_request("sess-1", day=day)
		self.assertValid("einvoice_4.xsd", request)
		key = request.find("INVOICE_SEARCH_KEY")
		self.assertEqual(
			[key.findtext(tag) for tag in ("DATE_TYPE", "START_DATE", "END_DATE", "READ_INCLUDED")],
			["CREATE", "2026-12-01", "2026-12-01", "true"],
		)
		request = soap.incoming_despatches_request("sess-1", day=day)
		self.assertValid("edespatch_2.xsd", request)
		key = request.find("SEARCH_KEY")
		self.assertEqual(
			[key.findtext(tag) for tag in ("DATE_TYPE", "START_DATE", "END_DATE", "READ_INCLUDED")],
			["CREATE", "2026-12-01", "2026-12-01", "true"],
		)

	def test_incoming_despatches_and_marking(self):
		request = soap.incoming_despatches_request("sess-1", limit=500)
		self.assertValid("edespatch_2.xsd", request)
		key = request.find("SEARCH_KEY")
		self.assertEqual((key.findtext("LIMIT"), key.findtext("READ_INCLUDED"), key.findtext("DIRECTION")), ("100", "false", "IN"))
		mark = soap.mark_despatches_request("sess-1", [UUID])
		self.assertValid("edespatch_2.xsd", mark)
		self.assertEqual((mark.find("MARK").get("value"), mark.find("MARK/DESPATCHADVICEINFO").get("UUID")), ("READ", UUID))

	def test_incoming_despatch_parsing(self):
		response = etree.fromstring(
			'<ns:GetDespatchAdviceResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl">'
			f'<DESPATCHADVICE ID="IRS2026000000009" UUID="{UUID}" DIRECTION="IN"><DESPATCHADVICEHEADER>'
			"<PROFILEID>TEMELIRSALIYE</PROFILEID><ISSUE_DATE>2026-11-28</ISSUE_DATE>"
			'<ACTUAL_SHIPMENT_DATE>2026-11-28</ACTUAL_SHIPMENT_DATE><SENDER VKN="1288331521" ALIAS="urn:mail:gb"/>'
			"<CDATE>2026-11-28T09:00:00</CDATE></DESPATCHADVICEHEADER>"
			f"<CONTENT>{base64.b64encode(UBL).decode()}</CONTENT></DESPATCHADVICE></ns:GetDespatchAdviceResponse>"
		)
		(row,) = soap.parse_incoming_despatches(response)
		self.assertEqual(
			(row["id"], row["uuid"], row["sender"], row["profileid"], row["cdate"], row["content"]),
			("IRS2026000000009", UUID, "1288331521", "TEMELIRSALIYE", "2026-11-28T09:00:00", UBL),
		)

	def test_check_user(self):
		request = soap.check_user_request("sess-1", "1234567890", "INVOICE")
		self.assertValid("auth_2.xsd", request)
		self.assertEqual((request.findtext("USER/IDENTIFIER"), request.findtext("DOCUMENT_TYPE")), ("1234567890", "INVOICE"))
		response = etree.fromstring(
			'<ns:CheckUserResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl">'
			"<USER><IDENTIFIER>1234567890</IDENTIFIER><ALIAS>urn:mail:defaultpk@firma.com</ALIAS><UNIT>PK</UNIT>"
			"<DOCUMENT_TYPE>INVOICE</DOCUMENT_TYPE><ALIAS_CREATION_TIME>2024-01-01T00:00:00</ALIAS_CREATION_TIME></USER>"
			"<USER><IDENTIFIER>1234567890</IDENTIFIER><ALIAS>urn:mail:eskipk@firma.com</ALIAS><UNIT>PK</UNIT>"
			"<DELETED>Y</DELETED><DOCUMENT_TYPE>INVOICE</DOCUMENT_TYPE></USER>"
			"</ns:CheckUserResponse>"
		)
		users = soap.parse_check_user(response)
		self.assertEqual([(u["alias"], u["unit"], u["deleted"], u["alias_creation_time"]) for u in users], [
			("urn:mail:defaultpk@firma.com", "PK", None, "2024-01-01T00:00:00"),
			("urn:mail:eskipk@firma.com", "PK", "Y", None),
		])

	def test_incoming_receipts_and_marking(self):
		request = soap.incoming_receipts_request("sess-1", limit=500)
		self.assertValid("edespatch_2.xsd", request)
		key = request.find("SEARCH_KEY")
		self.assertEqual((key.findtext("LIMIT"), key.findtext("READ_INCLUDED"), key.findtext("DIRECTION")), ("100", "false", "IN"))
		mark = soap.mark_receipts_request("sess-1", [UUID])
		self.assertValid("edespatch_2.xsd", mark)
		self.assertEqual((mark.find("MARK").get("value"), mark.find("MARK/RECEIPTADVICEINFO").get("UUID")), ("READ", UUID))

	def test_incoming_receipt_parsing(self):
		response = etree.fromstring(
			'<ns:GetReceiptAdviceResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl">'
			f'<RECEIPTADVICE ID="IRY2026000000003" UUID="{UUID}" DIRECTION="IN"><RECEIPTADVICEHEADER>'
			"<PROFILEID>TEMELIRSALIYE</PROFILEID><ISSUE_DATE>2026-11-29</ISSUE_DATE>"
			'<SENDER VKN="9876543210" ALIAS="urn:mail:pk"/>'
			"<DESPATCH_ADVICE_UUID>D-UUID</DESPATCH_ADVICE_UUID><DESPATCH_ADVICE_ID>IRS2026000000004</DESPATCH_ADVICE_ID>"
			"<CDATE>2026-11-29T09:00:00</CDATE></RECEIPTADVICEHEADER>"
			f"<CONTENT>{base64.b64encode(UBL).decode()}</CONTENT></RECEIPTADVICE></ns:GetReceiptAdviceResponse>"
		)
		(row,) = soap.parse_incoming_receipts(response)
		self.assertEqual(
			(row["id"], row["uuid"], row["sender"], row["despatch_advice_uuid"], row["despatch_advice_id"], row["content"]),
			("IRY2026000000003", UUID, "9876543210", "D-UUID", "IRS2026000000004", UBL),
		)

	def test_send_receipt(self):
		request = soap.send_receipt_request(
			"sess-1", UBL, UUID, "IRY2026000000001", "IRY", sender_vkn="1234567890", receiver_vkn="1288331521"
		)
		self.assertValid("edespatch_2.xsd", request)
		self.assertEqual((request.findtext("ID_ASSIGN_FLAG"), request.findtext("ID_ASSIGN_PREFIX")), ("true", "IRY"))
		self.assertEqual(request.find("RECEIPTADVICE").get("UUID"), UUID)
		self.assertEqual(base64.b64decode(request.findtext("RECEIPTADVICE/CONTENT")), UBL)

	def test_despatch_status(self):
		self.assertValid("edespatch_2.xsd", soap.despatch_status_request("sess-1", [UUID]))

	def test_invoice_answer(self):
		request = soap.invoice_answer_request("sess-1", UUID, "RED", "Fiyat hatalı")
		self.assertValid("einvoice_4.xsd", request)
		self.assertEqual(
			(request.findtext("STATUS"), request.find("INVOICE").get("UUID"), request.findtext("DESCRIPTION")),
			("RED", UUID, "Fiyat hatalı"),
		)
		self.assertValid("einvoice_4.xsd", soap.invoice_answer_request("sess-1", UUID, "KABUL"))
		with self.assertRaises(frappe.ValidationError):
			soap.invoice_answer_request("sess-1", UUID, "IADE")

	def test_earchive_status(self):
		self.assertValid("earchive_5.xsd", soap.earchive_status_request("sess-1", [UUID]))


class FakeCache:
	def __init__(self) -> None:
		self.store: dict[str, object] = {}

	def get_value(self, key: str) -> object:
		return self.store.get(key)

	def set_value(self, key: str, value: object, expires_in_sec: int | None = None) -> None:
		self.store[key] = value

	def delete_value(self, key: str) -> None:
		self.store.pop(key, None)


class TestClient(UnitTestCase):
	def setUp(self):
		self.cache = FakeCache()
		patcher = patch(f"{MODULE}.frappe.cache", self.cache)
		patcher.start()
		self.addCleanup(patcher.stop)
		self.client = soap.IzibizSoapClient("Test Co", {s: f"https://test.example.com/{s}" for s in ("auth", "einvoice", "earchive", "edespatch")}, USERNAME, PASSWORD)

	def test_send_logs_in_once_and_returns_assigned_number(self):
		with patch(f"{MODULE}.requests.post", side_effect=[LOGIN_OK, SEND_OK, SEND_OK]) as post:
			first = self.client.send_invoice(UBL, UUID, "TSK2026000000001", "ABC", sender_vkn="1234567890")
			self.client.send_invoice(UBL, UUID, "TSK2026000000002", "ABC", sender_vkn="1234567890")

		self.assertEqual(first, "ABC2026000000007")
		self.assertEqual(post.call_count, 3)  # one login, two sends
		self.assertEqual(post.call_args_list[0].args[0], "https://test.example.com/auth")
		self.assertEqual(post.call_args_list[1].args[0], "https://test.example.com/einvoice")
		self.assertIn(b"<SESSION_ID>sess-1</SESSION_ID>", post.call_args_list[1].kwargs["data"])

	def test_despatch_is_sent_to_the_despatch_service(self):
		sent = _envelope(
			'<ns:SendDespatchAdviceResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl">'
			"<DESPATCH_ID>IRS2026000000004</DESPATCH_ID></ns:SendDespatchAdviceResponse>"
		)
		status = _envelope(
			'<ns:GetDespatchAdviceStatusResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl"><DESPATCHADVICE_STATUS>'
			f"<UUID>{UUID}</UUID><STATUS>SUCCEED</STATUS><GIB_STATUS_CODE>1300</GIB_STATUS_CODE>"
			"</DESPATCHADVICE_STATUS></ns:GetDespatchAdviceStatusResponse>"
		)
		with patch(f"{MODULE}.requests.post", side_effect=[LOGIN_OK, sent, status]) as post:
			number = self.client.send_despatch(UBL, UUID, "IRS2026000000001", "IRS", sender_vkn="1234567890")
			rows = self.client.despatch_status([UUID])

		self.assertEqual(number, "IRS2026000000004")
		self.assertEqual(post.call_args_list[1].args[0], "https://test.example.com/edespatch")
		self.assertEqual((rows[0]["uuid"], rows[0]["gib_status_code"]), (UUID, "1300"))

	def test_each_service_goes_to_its_own_address(self):
		"""Each service is called at the full address entered in İzibiz Ayarları; the app adds no path."""
		addresses = {
			"auth": "https://a.example.com/login",
			"einvoice": "https://a.example.com/fatura/",
			"earchive": "https://b.example.com/arsiv",
			"edespatch": "https://c.example.com/irsaliye",
		}
		client = soap.IzibizSoapClient("Test Co", addresses, USERNAME, PASSWORD)
		self.assertEqual(
			[client._address(service) for service in addresses],
			["https://a.example.com/login", "https://a.example.com/fatura", "https://b.example.com/arsiv", "https://c.example.com/irsaliye"],
		)

	def test_error_is_reported_and_session_dropped(self):
		with patch(f"{MODULE}.requests.post", side_effect=[LOGIN_OK, SEND_ERROR]):
			with self.assertRaises(frappe.ValidationError) as raised:
				self.client.send_invoice(UBL, UUID, "TSK2026000000001", "ABC", sender_vkn="1234567890")
		self.assertIn("10002", str(raised.exception))
		self.assertIsNone(self.cache.get_value(soap.session_cache_key("Test Co")))

	def _error(self, response: str, inner: str):
		return _envelope(
			f'<ns:{response} xmlns:ns="http://schemas.i2i.com/ei/wsdl"><ERROR_TYPE><INTL_TXN_ID>1</INTL_TXN_ID>{inner}</ERROR_TYPE></ns:{response}>'
		)

	def test_code_zero_without_description_is_success(self):
		for inner in ("<ERROR_CODE>0</ERROR_CODE>", "<ERROR_CODE>0</ERROR_CODE><ERROR_SHORT_DES></ERROR_SHORT_DES>"):
			answer = self._error("MarkReceiptAdviceResponse", inner)
			with self.subTest(inner=inner), patch(f"{MODULE}.requests.post", side_effect=[LOGIN_OK, answer]):
				self.client.mark_receipts_received([UUID])
				self.assertTrue(self.cache.get_value(soap.session_cache_key("Test Co")))
			self.cache.store.clear()

	def test_other_codes_and_descriptions_are_errors(self):
		for inner, shown in (
			("<ERROR_CODE>-1</ERROR_CODE><ERROR_SHORT_DES></ERROR_SHORT_DES>", "-1"),
			("<ERROR_CODE>0</ERROR_CODE><ERROR_SHORT_DES>Kayıt yok</ERROR_SHORT_DES>", "Kayıt yok"),
			("<ERROR_CODE>10008</ERROR_CODE><ERROR_SHORT_DES></ERROR_SHORT_DES><ERROR_LONG_DES>Belge bulunamadı</ERROR_LONG_DES>", "Belge bulunamadı"),
			("<ERROR_SHORT_DES></ERROR_SHORT_DES>", "ayrıntı yok"),
		):
			answer = self._error("MarkReceiptAdviceResponse", inner)
			with self.subTest(inner=inner), patch(f"{MODULE}.requests.post", side_effect=[LOGIN_OK, answer]):
				with self.assertRaises(frappe.ValidationError) as raised:
					self.client.mark_receipts_received([UUID])
				self.assertIn(shown, str(raised.exception))
			self.cache.store.clear()

	def test_a_sending_without_a_number_fails_even_with_code_zero(self):
		answer = self._error("SendInvoiceResponse", "<ERROR_CODE>0</ERROR_CODE>")
		with patch(f"{MODULE}.requests.post", side_effect=[LOGIN_OK, answer]):
			with self.assertRaises(frappe.ValidationError):
				self.client.send_invoice(UBL, UUID, "TSK2026000000001", "ABC", sender_vkn="1234567890")

	def test_soap_fault_and_network_error_do_not_leak_credentials(self):
		fault = _envelope("<soapenv:Fault><faultcode>Server</faultcode><faultstring>Kullanıcı hatalı</faultstring></soapenv:Fault>")
		for side_effect in ([fault], requests.ConnectionError(f"down {PASSWORD}")):
			with self.subTest(side_effect=side_effect), patch(f"{MODULE}.requests.post", side_effect=side_effect):
				with self.assertRaises(frappe.ValidationError) as raised:
					self.client.login()
				self.assertNotIn(PASSWORD, str(raised.exception))

	def test_incoming_invoice_parsing(self):
		buffer = io.BytesIO()
		with zipfile.ZipFile(buffer, "w") as archive:
			archive.writestr(f"{UUID}.xml", UBL)
		response = etree.fromstring(
			'<ns:GetInvoiceResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl">'
			f'<INVOICE ID="ABC2026000000001" UUID="{UUID}"><HEADER><SENDER>1288331521</SENDER>'
			'<SUPPLIER>AAA A.Ş.</SUPPLIER><ISSUE_DATE>2026-11-27</ISSUE_DATE>'
			'<PAYABLE_AMOUNT currencyID="TRY">120.50</PAYABLE_AMOUNT><PROFILEID>TICARIFATURA</PROFILEID></HEADER>'
			f"<CONTENT>{base64.b64encode(UBL).decode()}</CONTENT></INVOICE>"
			f'<INVOICE ID="ABC2026000000002" UUID="{UUID.lower()}">'
			f"<CONTENT>{base64.b64encode(buffer.getvalue()).decode()}</CONTENT></INVOICE>"
			"</ns:GetInvoiceResponse>"
		)
		first, zipped = soap.parse_incoming_invoices(response)
		self.assertEqual(
			(first["id"], first["uuid"], first["sender"], first["payable_amount"], first["currency"]),
			("ABC2026000000001", UUID, "1288331521", "120.50", "TRY"),
		)
		self.assertEqual(first["content"], UBL)
		self.assertEqual(zipped["content"], UBL)
		self.assertIsNone(zipped["sender"])

	def test_export_customs_fields_are_parsed(self):
		response = etree.fromstring(
			'<ns:GetInvoiceStatusResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl"><INVOICE_STATUS>'
			"<STATUS>SUCCEED</STATUS><STATUS_DESCRIPTION>ok</STATUS_DESCRIPTION><GIB_STATUS_CODE>1300</GIB_STATUS_CODE>"
			"<GTB_REFNO>26TR0001</GTB_REFNO><GTB_GCB_TESCILNO>26341300EX000123</GTB_GCB_TESCILNO>"
			"<GTB_FIILI_IHRACAT_TARIHI>2026-11-28</GTB_FIILI_IHRACAT_TARIHI><STATUS_CODE>1</STATUS_CODE>"
			"</INVOICE_STATUS></ns:GetInvoiceStatusResponse>"
		)
		result = soap.parse_invoice_status(response)
		self.assertEqual(
			(result["gtb_refno"], result["gtb_gcb_tescilno"], result["gtb_fiili_ihracat_tarihi"]),
			("26TR0001", "26341300EX000123", "2026-11-28"),
		)

	def test_status_parsing(self):
		status = _envelope(
			'<ns:GetInvoiceStatusResponse xmlns:ns="http://schemas.i2i.com/ei/wsdl"><INVOICE_STATUS>'
			"<STATUS>SUCCEED</STATUS><STATUS_DESCRIPTION>Başarılı</STATUS_DESCRIPTION><GIB_STATUS_CODE>1300</GIB_STATUS_CODE>"
			"<STATUS_CODE>COMMON</STATUS_CODE></INVOICE_STATUS></ns:GetInvoiceStatusResponse>"
		)
		with patch(f"{MODULE}.requests.post", side_effect=[LOGIN_OK, status]):
			result = self.client.invoice_status(UUID)
		self.assertEqual((result["status"], result["gib_status_code"]), ("SUCCEED", "1300"))


class TestDocReviewRequests(UnitTestCase):
	def test_series_is_left_out_when_resending(self):
		from izibiz_erpnext import izibiz_soap

		root = izibiz_soap.archive_invoice_request("S", b"<x/>", None)
		self.assertIsNone(root.find(".//SERI"))
		root = izibiz_soap.send_invoice_request("S", b"<x/>", "U", "LAG2026000000001", None, "1234567890")
		self.assertIsNone(root.find("SERI_PREFIX"))

	def test_cancel_earchive_request(self):
		from izibiz_erpnext import izibiz_soap

		root = izibiz_soap.cancel_earchive_request("S", "UUID-1", "LOG2026000000001", "İade", ["a@b.c"])
		content = root.find("CancelEArsivInvoiceContent")
		self.assertEqual(
			[(child.tag, child.text) for child in content],
			[
				("FATURA_UUID", "UUID-1"),
				("FATURA_ID", "LOG2026000000001"),
				("EARSIV_CANCEL_EMAIL", "a@b.c"),
				("IPTAL_NOTU", "İade"),
			],
		)


class TestEArchiveMailRequest(UnitTestCase):
	def test_email_request(self):
		from izibiz_erpnext import izibiz_soap

		root = izibiz_soap.email_earchive_request("S", "U-1", ["a@b.c"])
		self.assertEqual((root.findtext("FATURA_UUID"), root.findtext("EMAIL")), ("U-1", "a@b.c"))
