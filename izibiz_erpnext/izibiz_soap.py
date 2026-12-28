# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""İzibiz SOAP client: e-Fatura and e-Arşiv sending and status.

Messages follow İzibiz's WSDL/XSD, vendored in ``izibiz_erpnext/soap`` (document/literal
SOAP 1.1, empty SOAPAction, only the outer request element is namespace-qualified):

- AuthenticationWS: Login / Logout. A session lasts 8 hours; it is cached per company.
- EInvoiceWS: SendInvoice (``SERI_PREFIX`` makes İzibiz assign the number, returned in
  ``INVOICE_ID``), GetInvoiceStatus; incoming invoices: GetInvoice (DIRECTION IN, only those
  not yet marked as received), MarkInvoice (READ) and SendInvoiceResponseWithServerSign
  (KABUL / RED to a TICARIFATURA; İzibiz signs the application response).
- EArchiveWS: WriteToArchiveExtended (``SERI``), GetEArchiveInvoiceStatus.
- EIrsaliyeWS: SendDespatchAdvice (``ID_ASSIGN_FLAG`` / ``ID_ASSIGN_PREFIX`` make İzibiz
  assign the number, returned in ``DESPATCH_ID``), GetDespatchAdviceStatus; incoming
  despatches: GetDespatchAdvice (DIRECTION IN, not yet received) and MarkDespatchAdvice (READ);
  answers to them: SendReceiptAdvice (number assigned like despatches, returned in RECEIPT_ID).

UBL content is sent as base64 of the uncompressed XML (``COMPRESSED`` = N). Credentials and
session ids never appear in error messages.
"""

from __future__ import annotations

import base64
import io
import zipfile
from collections.abc import Iterable
from datetime import date, timedelta
from typing import Any

import frappe
import requests
from frappe import _
from lxml import etree

SETTINGS_DOCTYPE = "Izibiz Company Settings"
SOAP_ENV = "http://schemas.xmlsoap.org/soap/envelope/"
NS_WSDL = "http://schemas.i2i.com/ei/wsdl"
NS_ARCHIVE = "http://schemas.i2i.com/ei/wsdl/archive"
APPLICATION_NAME = "izibiz_erpnext"
CHANNEL_NAME = "ERPNext"
# Login has no session yet; İzibiz expects a placeholder in the mandatory SESSION_ID.
NO_SESSION = "-1"
SESSION_LIFETIME = timedelta(hours=7)  # İzibiz keeps a session for 8 hours
REQUEST_TIMEOUT = 60  # seconds
EARCHIVE_TYPES = ("NORMAL", "INTERNET")
# GetInvoice returns at most 100 invoices per request when the content is included.
INCOMING_LIMIT = 100
INCOMING_HEADER_FIELDS = (
	"SENDER",
	"RECEIVER",
	"SUPPLIER",
	"ISSUE_DATE",
	"PAYABLE_AMOUNT",
	"FROM",
	"PROFILEID",
	"INVOICE_TYPE_CODE",
	"STATUS",
	"GIB_STATUS_CODE",
	"RESPONSE_CODE",
	"ENVELOPE_IDENTIFIER",
	"CDATE",
)
INVOICE_ANSWERS = ("KABUL", "RED")

_PARSER = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)


def session_cache_key(company: str) -> str:
	return f"izibiz_erpnext:soap_session:{company}"


def clear_session(company: str) -> None:
	frappe.cache.delete_value(session_cache_key(company))


# Requests (pure; validated against İzibiz's XSD in tests) -------------------------------------


def _element(parent: etree._Element | None, tag: str, text: Any = None, **attributes: Any) -> etree._Element:
	element = etree.Element(tag) if parent is None else etree.SubElement(parent, tag)
	if text is not None:
		element.text = str(text)
	for key, value in attributes.items():
		if value is not None:
			element.set(key, str(value))
	return element


def _request(namespace: str, name: str, session_id: str) -> etree._Element:
	root = etree.Element(f"{{{namespace}}}{name}", nsmap={"ns": namespace})
	header = _element(root, "REQUEST_HEADER")
	_element(header, "SESSION_ID", session_id)
	_element(header, "APPLICATION_NAME", APPLICATION_NAME)
	_element(header, "CHANNEL_NAME", CHANNEL_NAME)
	_element(header, "COMPRESSED", "N")
	return root


def login_request(username: str, password: str) -> etree._Element:
	root = _request(NS_WSDL, "LoginRequest", NO_SESSION)
	_element(root, "USER_NAME", username)
	_element(root, "PASSWORD", password)
	return root


def logout_request(session_id: str) -> etree._Element:
	return _request(NS_WSDL, "LogoutRequest", session_id)


def send_invoice_request(
	session_id: str,
	xml: bytes,
	uuid: str,
	invoice_id: str,
	seri_prefix: str | None,
	sender_vkn: str,
	sender_alias: str | None = None,
	receiver_vkn: str | None = None,
	receiver_alias: str | None = None,
) -> etree._Element:
	root = _request(NS_WSDL, "SendInvoiceRequest", session_id)
	_element(root, "SENDER", vkn=sender_vkn, alias=sender_alias)
	if receiver_vkn or receiver_alias:
		_element(root, "RECEIVER", vkn=receiver_vkn, alias=receiver_alias)
	if seri_prefix:
		# İzibiz assigns the number from this series; a resent invoice keeps its own number.
		_element(root, "SERI_PREFIX", seri_prefix)
	invoice = _element(root, "INVOICE", ID=invoice_id, UUID=uuid)
	_element(invoice, "CONTENT", base64.b64encode(xml).decode("ascii"))
	return root


def invoice_status_request(session_id: str, uuid: str) -> etree._Element:
	root = _request(NS_WSDL, "GetInvoiceStatusRequest", session_id)
	_element(root, "INVOICE", UUID=uuid)
	return root


def archive_invoice_request(
	session_id: str,
	xml: bytes,
	seri: str | None,
	earchive_type: str = "NORMAL",
	emails: Iterable[str] = (),
) -> etree._Element:
	if earchive_type not in EARCHIVE_TYPES:
		frappe.throw(_("e-Arşiv türü {0} olmalı.").format(" / ".join(EARCHIVE_TYPES)))
	emails = [e for e in emails if e]
	root = _request(NS_ARCHIVE, "ArchiveInvoiceExtendedRequest", session_id)
	content = _element(root, "ArchiveInvoiceExtendedContent")
	properties = _element(content, "INVOICE_PROPERTIES")
	_element(properties, "EARSIV_FLAG", "Y")
	earchive = _element(properties, "EARSIV_PROPERTIES")
	_element(earchive, "EARSIV_TYPE", earchive_type)
	_element(earchive, "EARSIV_EMAIL_FLAG", "Y" if emails else "N")
	for email in emails:
		_element(earchive, "EARSIV_EMAIL", email)
	_element(earchive, "SUB_STATUS", "NEW")
	if seri:
		_element(earchive, "SERI", seri)
	_element(properties, "INVOICE_CONTENT", base64.b64encode(xml).decode("ascii"))
	return root


def cancel_earchive_request(
	session_id: str, uuid: str, invoice_id: str | None, note: str | None, emails: Iterable[str] = ()
) -> etree._Element:
	"""Cancel a sent e-Arşiv invoice (reported to GİB as cancelled)."""
	root = _request(NS_ARCHIVE, "CancelEArchiveInvoiceRequest", session_id)
	content = _element(root, "CancelEArsivInvoiceContent")
	_element(content, "FATURA_UUID", uuid)
	if invoice_id:
		_element(content, "FATURA_ID", invoice_id)
	emails = [e for e in emails if e]
	if emails:
		_element(content, "EARSIV_CANCEL_EMAIL", ",".join(emails))
	if note:
		_element(content, "IPTAL_NOTU", note)
	return root


def invoice_pdf_request(session_id: str, uuid: str, direction: str, content: str = "PDF") -> etree._Element:
	"""e-Fatura as PDF or signed XML (GetInvoiceWithType). İzibiz finds a document only with
	READ_INCLUDED."""
	root = _request(NS_WSDL, "GetInvoiceWithTypeRequest", session_id)
	key = _element(root, "INVOICE_SEARCH_KEY")
	_element(key, "UUID", uuid)
	_element(key, "TYPE", content)
	_element(key, "READ_INCLUDED", "true")
	_element(key, "DIRECTION", direction)
	_element(root, "HEADER_ONLY", "N")
	return root


def earchive_pdf_request(session_id: str, uuid: str, content: str = "PDF") -> etree._Element:
	"""A sent e-Arşiv invoice as PDF or signed XML (ReadFromArchive)."""
	root = _request(NS_ARCHIVE, "ArchiveInvoiceReadRequest", session_id)
	_element(root, "INVOICEID", uuid)
	_element(root, "PORTAL_DIRECTION", "OUT")
	_element(root, "PROFILE", content)
	return root


def despatch_pdf_request(
	session_id: str, operation: str, uuid: str, direction: str, content: str = "PDF"
) -> etree._Element:
	"""An e-İrsaliye (GetDespatchAdvice) or irsaliye yanıtı (GetReceiptAdvice) as PDF or signed XML."""
	root = _request(NS_WSDL, operation, session_id)
	key = _element(root, "SEARCH_KEY")
	_element(key, "UUID", uuid)
	_element(key, "READ_INCLUDED", "true")
	_element(key, "DIRECTION", direction)
	_element(key, "CONTENT_TYPE", content)
	_element(root, "HEADER_ONLY", "N")
	return root


def pdf_content(text: str | None) -> bytes | None:
	"""PDF bytes from İzibiz's base64 content, unzipped when it comes zipped; None when it is not a PDF."""
	data = file_content(text, ".pdf")
	return data if data and data[:4] == b"%PDF" else None


def xml_content(text: str | None) -> bytes | None:
	"""XML bytes from İzibiz's base64 content, unzipped when it comes zipped; None when it is not XML."""
	data = file_content(text, ".xml")
	return data if data and data.lstrip()[:1] == b"<" else None


def file_content(text: str | None, extension: str) -> bytes | None:
	if not text:
		return None
	data = base64.b64decode("".join(text.split()))
	if data[:2] == b"PK":
		with zipfile.ZipFile(io.BytesIO(data)) as archive:
			names = [n for n in archive.namelist() if n.lower().endswith(extension)] or archive.namelist()
			data = archive.read(names[0]) if names else b""
	return data or None


def email_earchive_request(session_id: str, uuid: str, emails: Iterable[str]) -> etree._Element:
	"""İzibiz e-mails a sent (signed) e-Arşiv invoice (GetEmailEarchiveInvoice)."""
	root = _request(NS_ARCHIVE, "GetEmailEarchiveInvoiceRequest", session_id)
	_element(root, "FATURA_UUID", uuid)
	_element(root, "EMAIL", ",".join(e for e in emails if e))
	return root


def earchive_status_request(session_id: str, uuids: Iterable[str]) -> etree._Element:
	root = _request(NS_ARCHIVE, "GetEArchiveInvoiceStatusRequest", session_id)
	for uuid in uuids:
		_element(root, "UUID", uuid)
	return root


def incoming_invoices_request(
	session_id: str, limit: int = INCOMING_LIMIT, day: date | None = None, direction: str = "IN"
) -> etree._Element:
	"""New incoming invoices with their content; those already marked as received are left out.
	With ``day``: every invoice that reached İzibiz that day (DATE_TYPE CREATE), received or not.
	``direction`` OUT (with ``day``): the invoices the company sent that day (trebelge.sent_fetch)."""
	root = _request(NS_WSDL, "GetInvoiceRequest", session_id)
	key = _element(root, "INVOICE_SEARCH_KEY")
	_element(key, "LIMIT", min(limit, INCOMING_LIMIT))
	if day:  # INVOICE_SEARCH_KEY is a sequence: DATE_TYPE, START_DATE, END_DATE before READ_INCLUDED
		_element(key, "DATE_TYPE", "CREATE")
		_element(key, "START_DATE", day.isoformat())
		_element(key, "END_DATE", day.isoformat())
	_element(key, "READ_INCLUDED", "true" if day else "false")
	_element(key, "DIRECTION", direction)
	_element(root, "HEADER_ONLY", "N")
	return root


def invoice_responses_request(session_id: str, uuid: str, direction: str = "OUT") -> etree._Element:
	"""The application responses (KABUL / RED) of the invoice ``uuid``, with their content:
	``direction`` OUT for those the company sent, IN for those it received."""
	root = _request(NS_WSDL, "GetInvoiceResponseRequest", session_id)
	key = _element(root, "INVOICE_SEARCH_KEY")
	_element(key, "UUID", uuid)  # INVOICE_SEARCH_KEY is a sequence: UUID before READ_INCLUDED, DIRECTION
	_element(key, "READ_INCLUDED", "true")
	_element(key, "DIRECTION", direction)
	_element(root, "HEADER_ONLY", "N")
	return root


def mark_invoices_request(session_id: str, uuids: Iterable[str], value: str = "READ") -> etree._Element:
	root = _request(NS_WSDL, "MarkInvoiceRequest", session_id)
	mark = _element(root, "MARK", value=value)
	for uuid in uuids:
		_element(mark, "INVOICE", UUID=uuid)
	return root


def send_despatch_request(
	session_id: str,
	xml: bytes,
	uuid: str,
	despatch_id: str,
	id_prefix: str,
	sender_vkn: str,
	sender_alias: str | None = None,
	receiver_vkn: str | None = None,
	receiver_alias: str | None = None,
) -> etree._Element:
	root = _request(NS_WSDL, "SendDespatchAdviceRequest", session_id)
	_element(root, "SENDER", vkn=sender_vkn, alias=sender_alias)
	_element(root, "RECEIVER", vkn=receiver_vkn, alias=receiver_alias)
	_element(root, "ID_ASSIGN_FLAG", "true")
	_element(root, "ID_ASSIGN_PREFIX", id_prefix)
	despatch = _element(root, "DESPATCHADVICE", ID=despatch_id, UUID=uuid)
	_element(despatch, "CONTENT", base64.b64encode(xml).decode("ascii"))
	return root


def incoming_despatches_request(
	session_id: str, limit: int = INCOMING_LIMIT, day: date | None = None, direction: str = "IN"
) -> etree._Element:
	"""New incoming e-İrsaliye with their content; those already marked as received are left out.
	With ``day``: every e-İrsaliye that reached İzibiz that day (DATE_TYPE CREATE), received or not.
	``direction`` OUT (with ``day``): the e-İrsaliye the company sent that day (trebelge.sent_fetch)."""
	root = _request(NS_WSDL, "GetDespatchAdviceRequest", session_id)
	key = _element(root, "SEARCH_KEY")
	_element(key, "LIMIT", min(limit, INCOMING_LIMIT))
	if day:  # SEARCH_KEY is a sequence: START_DATE, END_DATE before READ_INCLUDED, DATE_TYPE last
		_element(key, "START_DATE", day.isoformat())
		_element(key, "END_DATE", day.isoformat())
	_element(key, "READ_INCLUDED", "true" if day else "false")
	_element(key, "DIRECTION", direction)
	if day:
		_element(key, "DATE_TYPE", "CREATE")
	_element(root, "HEADER_ONLY", "N")
	return root


def mark_despatches_request(session_id: str, uuids: Iterable[str], value: str = "READ") -> etree._Element:
	root = _request(NS_WSDL, "MarkDespatchAdviceRequest", session_id)
	mark = _element(root, "MARK", value=value)
	for uuid in uuids:
		_element(mark, "DESPATCHADVICEINFO", UUID=uuid)
	return root


def incoming_receipts_request(session_id: str, limit: int = INCOMING_LIMIT) -> etree._Element:
	"""New e-İrsaliye answers (ReceiptAdvice) from receivers; those marked as received are left out."""
	root = _request(NS_WSDL, "GetReceiptAdviceRequest", session_id)
	key = _element(root, "SEARCH_KEY")
	_element(key, "LIMIT", min(limit, INCOMING_LIMIT))
	_element(key, "READ_INCLUDED", "false")
	_element(key, "DIRECTION", "IN")
	_element(root, "HEADER_ONLY", "N")
	return root


def mark_receipts_request(session_id: str, uuids: Iterable[str], value: str = "READ") -> etree._Element:
	root = _request(NS_WSDL, "MarkReceiptAdviceRequest", session_id)
	mark = _element(root, "MARK", value=value)
	for uuid in uuids:
		_element(mark, "RECEIPTADVICEINFO", UUID=uuid)
	return root


def send_receipt_request(
	session_id: str,
	xml: bytes,
	uuid: str,
	receipt_id: str,
	id_prefix: str,
	sender_vkn: str,
	sender_alias: str | None = None,
	receiver_vkn: str | None = None,
	receiver_alias: str | None = None,
) -> etree._Element:
	root = _request(NS_WSDL, "SendReceiptAdviceRequest", session_id)
	_element(root, "SENDER", vkn=sender_vkn, alias=sender_alias)
	_element(root, "RECEIVER", vkn=receiver_vkn, alias=receiver_alias)
	_element(root, "ID_ASSIGN_FLAG", "true")
	_element(root, "ID_ASSIGN_PREFIX", id_prefix)
	receipt = _element(root, "RECEIPTADVICE", ID=receipt_id, UUID=uuid)
	_element(receipt, "CONTENT", base64.b64encode(xml).decode("ascii"))
	return root


def despatch_status_request(session_id: str, uuids: Iterable[str]) -> etree._Element:
	root = _request(NS_WSDL, "GetDespatchAdviceStatusRequest", session_id)
	for uuid in uuids:
		_element(root, "UUID", uuid)
	return root


def check_user_request(session_id: str, tax_id: str, document_type: str) -> etree._Element:
	"""Is ``tax_id`` registered at GİB for ``document_type`` (INVOICE or DESPATCHADVICE)?"""
	root = _request(NS_WSDL, "CheckUserRequest", session_id)
	_element(_element(root, "USER"), "IDENTIFIER", tax_id)
	_element(root, "DOCUMENT_TYPE", document_type)
	return root


def parse_check_user(response: etree._Element) -> list[dict[str, str | None]]:
	"""The party's GİB labels (aliases): identifier, alias, unit (GB/PK), document type, deleted,
	alias creation time."""
	return [
		{
			field.lower(): _text(user, field)
			for field in ("IDENTIFIER", "ALIAS", "UNIT", "DOCUMENT_TYPE", "DELETED", "ALIAS_CREATION_TIME")
		}
		for user in response.iterfind("USER")
	]


def invoice_answer_request(session_id: str, uuid: str, answer: str, description: str | None = None) -> etree._Element:
	"""Accept (KABUL) or reject (RED) an incoming TICARIFATURA."""
	if answer not in INVOICE_ANSWERS:
		frappe.throw(_("Yanıt {0} olmalı.").format(" / ".join(INVOICE_ANSWERS)))
	root = _request(NS_WSDL, "SendInvoiceResponseWithServerSignRequest", session_id)
	_element(root, "STATUS", answer)
	_element(root, "INVOICE", UUID=uuid)
	if description:
		_element(root, "DESCRIPTION", description)
	return root


# Responses ------------------------------------------------------------------------------------


def _text(element: etree._Element, path: str) -> str | None:
	value = element.findtext(path)
	return value.strip() if value else None


def _error_description(error: etree._Element) -> str | None:
	return _text(error, "ERROR_SHORT_DES") or _text(error, "ERROR_LONG_DES")


def _is_success(error: etree._Element) -> bool:
	"""İzibiz answers a successful MarkReceiptAdvice with an ERROR_TYPE of code 0 and no description."""
	return _text(error, "ERROR_CODE") == "0" and not _error_description(error)


def parse_invoice_status(response: etree._Element) -> dict[str, str | None]:
	status = response.find("INVOICE_STATUS")
	source = status if status is not None else response
	result = {
		field.lower(): _text(source, field)
		for field in (
			"STATUS",
			"STATUS_DESCRIPTION",
			"STATUS_CODE",
			"GIB_STATUS_CODE",
			"GIB_STATUS_DESCRIPTION",
			"RESPONSE_CODE",
			"RESPONSE_DESCRIPTION",
			"GTB_REFNO",
			"GTB_GCB_TESCILNO",
			"GTB_FIILI_IHRACAT_TARIHI",
		)
	}
	# The invoice number İzibiz gave it (attribute ID), used to recover a send whose answer was lost.
	result["invoice_id"] = status.get("ID") if status is not None else None
	return result


def parse_earchive_status(response: etree._Element) -> list[dict[str, str | None]]:
	return [
		{
			field.lower(): _text(header, field)
			for field in ("INVOICE_ID", "UUID", "STATUS", "STATUS_DESC", "EMAIL_STATUS", "REPORT_ID")
		}
		for header in response.iterfind("INVOICE/HEADER")
	]


def parse_incoming_invoices(response: etree._Element) -> list[dict[str, Any]]:
	invoices = []
	for invoice in response.iterfind("INVOICE"):
		header = invoice.find("HEADER")
		row: dict[str, Any] = {"id": invoice.get("ID"), "uuid": invoice.get("UUID")}
		for field in INCOMING_HEADER_FIELDS:
			row[field.lower()] = _text(header, field) if header is not None else None
		amount = header.find("PAYABLE_AMOUNT") if header is not None else None
		row["currency"] = amount.get("currencyID") if amount is not None else None
		content = invoice.findtext("CONTENT")
		row["content"] = _content(content) if content else None
		invoices.append(row)
	return invoices


def parse_invoice_responses(response: etree._Element) -> list[dict[str, Any]]:
	"""GetInvoiceResponse: each DOCUMENT's header fields (lower case) and its XML (``content``)."""
	documents = []
	for document in response.iterfind("DOCUMENT"):
		header = document.find("HEADER")
		row: dict[str, Any] = {key.lower(): value for key, value in document.attrib.items()}
		if header is not None:
			row.update({etree.QName(child).localname.lower(): (child.text or "").strip() or None for child in header})
		content = document.findtext("CONTENT")
		row["content"] = _content(content) if content else None
		documents.append(row)
	return documents


def _content(encoded: str) -> bytes:
	"""Invoice XML from base64 content; a zipped content (COMPRESSED=Y) is unpacked."""
	data = base64.b64decode(encoded)
	if data[:4] == b"PK\x03\x04":
		with zipfile.ZipFile(io.BytesIO(data)) as archive:
			data = archive.read(archive.namelist()[0])
	return data


def parse_incoming_despatches(response: etree._Element) -> list[dict[str, Any]]:
	despatches = []
	for despatch in response.iterfind("DESPATCHADVICE"):
		header = despatch.find("DESPATCHADVICEHEADER")
		row: dict[str, Any] = {"id": despatch.get("ID"), "uuid": despatch.get("UUID")}
		for field in ("PROFILEID", "ISSUE_DATE", "ACTUAL_SHIPMENT_DATE", "CDATE"):
			row[field.lower()] = _text(header, field) if header is not None else None
		sender = header.find("SENDER") if header is not None else None
		row["sender"] = sender.get("VKN") if sender is not None else None
		content = despatch.findtext("CONTENT")
		row["content"] = _content(content) if content else None
		despatches.append(row)
	return despatches


def parse_incoming_receipts(response: etree._Element) -> list[dict[str, Any]]:
	receipts = []
	for receipt in response.iterfind("RECEIPTADVICE"):
		header = receipt.find("RECEIPTADVICEHEADER")
		row: dict[str, Any] = {"id": receipt.get("ID"), "uuid": receipt.get("UUID")}
		for field in ("PROFILEID", "ISSUE_DATE", "DESPATCH_ADVICE_UUID", "DESPATCH_ADVICE_ID", "CDATE"):
			row[field.lower()] = _text(header, field) if header is not None else None
		sender = header.find("SENDER") if header is not None else None
		row["sender"] = sender.get("VKN") if sender is not None else None
		content = receipt.findtext("CONTENT")
		row["content"] = _content(content) if content else None
		receipts.append(row)
	return receipts


def parse_despatch_status(response: etree._Element) -> list[dict[str, str | None]]:
	return [
		{
			field.lower(): _text(status, field)
			for field in (
				"ID",
				"UUID",
				"STATUS",
				"STATUS_CODE",
				"STATUS_DESCRIPTION",
				"GIB_STATUS_CODE",
				"GIB_STATUS_DESCRIPTION",
				"RESPONSE_CODE",
				"RESPONSE_DESCRIPTION",
			)
		}
		for status in response.iterfind("DESPATCHADVICE_STATUS")
	]


# Client ---------------------------------------------------------------------------------------


class IzibizSoapClient:
	def __init__(self, company: str, urls: dict[str, str], username: str, password: str) -> None:
		"""``urls``: the host of each web service (auth, einvoice, earchive, edespatch), as
		İzibiz Ayarları gives them for the company's server."""
		self.company = company
		self.urls = {service: url.rstrip("/") for service, url in urls.items()}
		self.username = username
		self.password = password

	@classmethod
	def for_company(cls, company: str) -> IzibizSoapClient:
		if not frappe.db.exists(SETTINGS_DOCTYPE, company):
			frappe.throw(_("{0} için İzibiz ayarı yok.").format(company))
		settings = frappe.get_doc(SETTINGS_DOCTYPE, company)
		password = settings.get_password("password", raise_exception=False)
		if not settings.username or not password:
			frappe.throw(_("İzibiz kullanıcı adı ve şifresi {0} için girilmemiş.").format(company))
		from izibiz_erpnext.izibiz_erpnext.doctype.izibiz_settings.izibiz_settings import service_urls

		return cls(company, service_urls(settings.environment), settings.username, password)

	# Session ----------------------------------------------------------------------------------

	def session_id(self) -> str:
		return frappe.cache.get_value(session_cache_key(self.company)) or self.login()

	def login(self) -> str:
		response = self._call("auth", login_request(self.username, self.password), with_session=False)
		session_id = _text(response, "SESSION_ID")
		if not session_id:
			frappe.throw(_("İzibiz oturum açma yanıtında oturum bilgisi yok."), title=_("İzibiz"))
		frappe.cache.set_value(
			session_cache_key(self.company), session_id, expires_in_sec=int(SESSION_LIFETIME.total_seconds())
		)
		return session_id

	def logout(self) -> None:
		session_id = frappe.cache.get_value(session_cache_key(self.company))
		clear_session(self.company)
		if session_id:
			self._call("auth", logout_request(session_id), with_session=False)

	# Operations -------------------------------------------------------------------------------

	def send_invoice(
		self, xml: bytes, uuid: str, invoice_id: str, seri_prefix: str | None, **parties: str | None
	) -> str:
		"""Send an e-Fatura; returns the invoice number İzibiz assigned."""
		response = self._call(
			"einvoice", send_invoice_request(self.session_id(), xml, uuid, invoice_id, seri_prefix, **parties)
		)
		return self._assigned_number(response)

	def invoice_status(self, uuid: str) -> dict[str, str | None]:
		return parse_invoice_status(self._call("einvoice", invoice_status_request(self.session_id(), uuid)))

	def invoice_responses(self, uuid: str, direction: str = "OUT") -> list[dict[str, Any]]:
		"""The application responses of an invoice (GetInvoiceResponse), with their XML."""
		return parse_invoice_responses(
			self._call("einvoice", invoice_responses_request(self.session_id(), uuid, direction))
		)

	def archive_invoice(
		self, xml: bytes, seri: str | None, earchive_type: str = "NORMAL", emails: Iterable[str] = ()
	) -> str:
		"""Send an e-Arşiv invoice; returns the invoice number İzibiz assigned."""
		response = self._call(
			"earchive", archive_invoice_request(self.session_id(), xml, seri, earchive_type, emails)
		)
		return self._assigned_number(response)

	def cancel_earchive(
		self, uuid: str, invoice_id: str | None = None, note: str | None = None, emails: Iterable[str] = ()
	) -> None:
		self._call("earchive", cancel_earchive_request(self.session_id(), uuid, invoice_id, note, emails))

	def document_pdf(self, kind: str, uuid: str, direction: str = "OUT") -> bytes | None:
		"""İzibiz's own PDF of an e-document (kind: e-Fatura, e-Arşiv, e-İrsaliye, İrsaliye Yanıtı)."""
		return pdf_content(self._document(kind, uuid, direction, "PDF"))

	def signed_xml(self, kind: str, uuid: str, direction: str = "OUT") -> bytes | None:
		"""The signed UBL-TR XML İzibiz holds of an e-document."""
		return xml_content(self._document(kind, uuid, direction, "XML"))

	def _document(self, kind: str, uuid: str, direction: str, content: str) -> str | None:
		if kind == "e-Fatura":
			response = self._call("einvoice", invoice_pdf_request(self.session_id(), uuid, direction, content))
			node = response.find(".//CONTENT")
		elif kind == "e-Arşiv":
			response = self._call("earchive", earchive_pdf_request(self.session_id(), uuid, content))
			node = response.find("INVOICE")
		else:
			operation = "GetDespatchAdviceRequest" if kind == "e-İrsaliye" else "GetReceiptAdviceRequest"
			response = self._call(
				"edespatch", despatch_pdf_request(self.session_id(), operation, uuid, direction, content)
			)
			node = response.find(".//CONTENT")
		return node.text if node is not None else None

	def email_earchive(self, uuid: str, emails: Iterable[str]) -> None:
		self._call("earchive", email_earchive_request(self.session_id(), uuid, emails))

	def earchive_status(self, uuids: Iterable[str]) -> list[dict[str, str | None]]:
		return parse_earchive_status(self._call("earchive", earchive_status_request(self.session_id(), uuids)))

	def incoming_invoices(
		self, limit: int = INCOMING_LIMIT, day: date | None = None, direction: str = "IN"
	) -> list[dict[str, Any]]:
		"""Incoming e-Fatura not yet marked as received (with ``day``: all of that day), with their UBL
		content; ``direction`` OUT with ``day``: those the company sent that day."""
		return parse_incoming_invoices(
			self._call("einvoice", incoming_invoices_request(self.session_id(), limit, day, direction))
		)

	def mark_received(self, uuids: Iterable[str]) -> None:
		"""Mark incoming invoices as received, so GetInvoice no longer lists them."""
		uuids = list(uuids)
		if uuids:
			self._call("einvoice", mark_invoices_request(self.session_id(), uuids))

	def send_despatch(
		self, xml: bytes, uuid: str, despatch_id: str, id_prefix: str, **parties: str | None
	) -> str:
		"""Send an e-İrsaliye; returns the despatch number İzibiz assigned."""
		response = self._call(
			"edespatch", send_despatch_request(self.session_id(), xml, uuid, despatch_id, id_prefix, **parties)
		)
		number = _text(response, "DESPATCH_ID")
		if not number:
			frappe.throw(_("İzibiz yanıtında irsaliye numarası yok."), title=_("İzibiz"))
		return number

	def incoming_despatches(
		self, limit: int = INCOMING_LIMIT, day: date | None = None, direction: str = "IN"
	) -> list[dict[str, Any]]:
		"""Incoming e-İrsaliye not yet marked as received (with ``day``: all of that day), with their UBL
		content; ``direction`` OUT with ``day``: those the company sent that day."""
		return parse_incoming_despatches(
			self._call("edespatch", incoming_despatches_request(self.session_id(), limit, day, direction))
		)

	def mark_despatches_received(self, uuids: Iterable[str]) -> None:
		uuids = list(uuids)
		if uuids:
			self._call("edespatch", mark_despatches_request(self.session_id(), uuids))

	def incoming_receipts(self, limit: int = INCOMING_LIMIT) -> list[dict[str, Any]]:
		"""Answers to our e-İrsaliye not yet marked as received, with their UBL content."""
		return parse_incoming_receipts(self._call("edespatch", incoming_receipts_request(self.session_id(), limit)))

	def mark_receipts_received(self, uuids: Iterable[str]) -> None:
		uuids = list(uuids)
		if uuids:
			self._call("edespatch", mark_receipts_request(self.session_id(), uuids))

	def send_receipt(self, xml: bytes, uuid: str, receipt_id: str, id_prefix: str, **parties: str | None) -> str:
		"""Send an e-İrsaliye answer (ReceiptAdvice); returns the number İzibiz assigned."""
		response = self._call(
			"edespatch", send_receipt_request(self.session_id(), xml, uuid, receipt_id, id_prefix, **parties)
		)
		number = _text(response, "RECEIPT_ID")
		if not number:
			frappe.throw(_("İzibiz yanıtında irsaliye yanıtı numarası yok."), title=_("İzibiz"))
		return number

	def despatch_status(self, uuids: Iterable[str]) -> list[dict[str, str | None]]:
		return parse_despatch_status(self._call("edespatch", despatch_status_request(self.session_id(), uuids)))

	def check_user(self, tax_id: str, document_type: str) -> list[dict[str, str | None]]:
		"""GİB labels of a tax id for INVOICE or DESPATCHADVICE (CheckUser)."""
		return parse_check_user(self._call("auth", check_user_request(self.session_id(), tax_id, document_type)))

	def answer_invoice(self, uuid: str, answer: str, description: str | None = None) -> None:
		"""Send KABUL or RED for an incoming TICARIFATURA."""
		self._call("einvoice", invoice_answer_request(self.session_id(), uuid, answer, description))

	# Transport --------------------------------------------------------------------------------

	@staticmethod
	def _assigned_number(response: etree._Element) -> str:
		number = _text(response, "INVOICE_ID")
		if not number:
			frappe.throw(_("İzibiz yanıtında fatura numarası yok."), title=_("İzibiz"))
		return number

	def _address(self, service: str) -> str:
		return self.urls[service]  # the full address entered in İzibiz Ayarları

	def _call(self, service: str, request: etree._Element, with_session: bool = True) -> etree._Element:
		envelope = etree.Element(f"{{{SOAP_ENV}}}Envelope", nsmap={"soapenv": SOAP_ENV})
		etree.SubElement(envelope, f"{{{SOAP_ENV}}}Header")
		etree.SubElement(envelope, f"{{{SOAP_ENV}}}Body").append(request)
		try:
			response = requests.post(
				self._address(service),
				data=etree.tostring(envelope, xml_declaration=True, encoding="UTF-8"),
				headers={"Content-Type": "text/xml; charset=utf-8", "SOAPAction": '""'},
				timeout=REQUEST_TIMEOUT,
			)
		except requests.RequestException as e:
			frappe.throw(_("İzibiz'e bağlanılamadı: {0}").format(type(e).__name__), title=_("İzibiz"))
		try:
			body = etree.fromstring(response.content, _PARSER).find(f"{{{SOAP_ENV}}}Body")
		except etree.XMLSyntaxError:
			body = None
		if body is None or len(body) == 0:
			frappe.throw(
				_("İzibiz beklenmeyen bir yanıt döndü (HTTP {0}).").format(response.status_code), title=_("İzibiz")
			)
		result = body[0]
		if etree.QName(result).localname == "Fault":
			self._fail(_text(result, "faultstring") or "", result.find(".//ERROR_TYPE"), with_session)
		error = result.find("ERROR_TYPE")
		if error is not None and not _is_success(error):
			self._fail("", error, with_session)
		return result

	def _fail(self, fault: str, error: etree._Element | None, with_session: bool) -> None:
		if with_session:
			# The session may have expired; the next call logs in again.
			clear_session(self.company)
		code = _text(error, "ERROR_CODE") if error is not None else None
		message = (_error_description(error) if error is not None else None) or fault
		frappe.throw(
			_("İzibiz hatası{0}: {1}").format(f" ({code})" if code else "", message or _("ayrıntı yok")),
			title=_("İzibiz"),
		)
