"""İzibiz behind trebelge's integrator facade (TR GIB eBelge Company Settings → Entegratör).

trebelge builds, checks, keeps and follows every document (trebelge.sending, trebelge.received);
this class only carries it to and from İzibiz's web services and reads İzibiz's answers.

The company's sender mailboxes (GB) live on trebelge's settings; İzibiz answers for them through
CheckUser, and trebelge puts the right one on every document it hands over (``Outgoing``).
"""

from __future__ import annotations

import frappe
from frappe import _
from trebelge.integrators import Integrator, Outgoing, ReceivedAnswer, Status

from izibiz_erpnext.izibiz_soap import IzibizSoapClient

NAME = "izibiz"  # the id on TR GIB eBelge Company Settings → Entegratör
GIB_TYPES = {"e-Fatura": "INVOICE", "e-İrsaliye": "DESPATCHADVICE"}
SETTINGS = "Izibiz Company Settings"
# İzibiz error 10010: one request may be at most 5 MB (Base64 content included).
REQUEST_SIZE_LIMIT = 5 * 1024 * 1024
# GİB envelope status codes (GİB e-Fatura "Zarf Durum Kodları"): 1000 queued, 1100 processing, 1200
# envelope processed, 1210 not delivered yet (final only as 1215), 1220 no answer from the receiver
# yet (final only as 1230), 1300 completed; other codes are failures. İzibiz reports -1 while GİB has
# given no envelope code yet: still in progress.
GIB_IN_PROGRESS = {"-1", "1000", "1100", "1200", "1210", "1220"}
GIB_COMPLETED = "1300"
# e-Arşiv STATUS (İzibiz): 100-120 in progress (120 signed), 130 reported to GİB, 150 cancelled before
# reporting, 200 ID not found, 201 "İPTAL" after CancelEArchiveInvoice.
EARCHIVE_FINAL = {"130": "Tamamlandı", "150": "İptal Edildi", "200": "Hata", "201": "İptal Edildi"}
EARCHIVE_SIGNED = {"120", "130"}
SENT = "Gönderildi"
# İzibiz reports a commercial invoice's answer as KABUL / RED, ACCEPT / REJECT or, on live (GetInvoiceStatus,
# 18.12.2026), ACCEPTED / REJECTED.
ANSWERS = {
	"KABUL": "KABUL",
	"ACCEPT": "KABUL",
	"ACCEPTED": "KABUL",
	"RED": "RED",
	"REJECT": "RED",
	"REJECTED": "RED",
}
NS_UBL = {
	"cac": "urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2",
	"cbc": "urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2",
}


class Izibiz(Integrator):
	label = "İzibiz"
	incoming_types = ("e-Fatura", "e-İrsaliye")
	sent_types = ("e-Fatura", "e-İrsaliye")  # e-Arşiv after a check on a test account (izibiz_erpnext.sent_fetch)
	needs_receiver_alias = False  # İzibiz picks one of the receiver's mailboxes
	emails_after_signing = True  # an e-Arşiv invoice is e-mailed once İzibiz has signed it

	# Sending (trebelge.sending) ---------------------------------------------------------------

	def send_invoice(self, outgoing: Outgoing) -> str:
		"""SendInvoice (e-Fatura) or WriteToArchiveExtended (e-Arşiv); İzibiz numbers it in the
		series' prefix. An ETTN İzibiz already holds (10009, an earlier answer lost) is that invoice."""
		client = self._client(outgoing)
		try:
			if outgoing.document_type == "e-Arşiv":
				return client.archive_invoice(outgoing.xml, outgoing.prefix)
			return client.send_invoice(
				outgoing.xml,
				outgoing.ettn,
				outgoing.number,
				outgoing.prefix,
				sender_vkn=outgoing.sender_tax_id,
				sender_alias=outgoing.sender_alias,
				receiver_vkn=outgoing.receiver_tax_id,
				receiver_alias=outgoing.receiver_alias,
			)
		except frappe.ValidationError as e:
			number = self.find_invoice(outgoing) if "(10009)" in str(e) else None
			if not number:
				raise
			return number

	def find_invoice(self, outgoing: Outgoing) -> str | None:
		client = IzibizSoapClient.for_company(self.company)
		if outgoing.document_type == "e-Arşiv":
			rows = client.earchive_status([outgoing.ettn])
			return next((r.get("invoice_id") for r in rows if (r.get("uuid") or "").upper() == outgoing.ettn.upper()), None)
		return client.invoice_status(outgoing.ettn).get("invoice_id")

	def invoice_status(self, document_type: str, profile: str, ettn: str) -> Status:
		client = IzibizSoapClient.for_company(self.company)
		if document_type == "e-Arşiv":
			rows = client.earchive_status([ettn])
			row = rows[0] if rows else {}
			code = (row.get("status") or "").strip()
			return Status(EARCHIVE_FINAL.get(code[:3], SENT), code or None, row.get("status_desc"), signed=code[:3] in EARCHIVE_SIGNED)
		row = client.invoice_status(ettn)
		status = gib_status(row.get("gib_status_code"), row.get("response_code"))
		return Status(
			status,
			row.get("gib_status_code"),
			_with_buyer_reason(row.get("gib_status_description") or row.get("status_description"), row.get("response_description")),
			response_xml=self._buyer_response(client, ettn) if status in ("Kabul Edildi", "Reddedildi") else None,
			# Export invoices: the customs declaration the Ministry of Trade reports back.
			details={
				"gtb_refno": row.get("gtb_refno"),
				"gcb_tescil_no": row.get("gtb_gcb_tescilno"),
				"fiili_ihracat_tarihi": row.get("gtb_fiili_ihracat_tarihi"),
			},
		)

	def _buyer_response(self, client, ettn: str) -> bytes | None:
		"""The buyer's Uygulama Yanıtı (KABUL / RED) to our invoice (GetInvoiceResponse); None when it cannot
		be fetched now (asked again on the next status check). DIRECTION is our invoice's: OUT. With IN,
		İzibiz answers 10013 "kritere uygun fatura bulunamadı" (live, 18.12.2026)."""
		try:
			for document in client.invoice_responses(ettn, "OUT"):
				response = application_response(document.get("content"), ettn)
				if response:
					return response[3]
		except Exception:
			frappe.log_error(title=_("İzibiz alıcı uygulama yanıtı alınamadı: {0}").format(ettn))
		return None

	def send_despatch(self, outgoing: Outgoing) -> str:
		"""SendDespatchAdvice; İzibiz numbers it in the series' prefix."""
		return self._client(outgoing).send_despatch(
			outgoing.xml,
			outgoing.ettn,
			outgoing.number,
			outgoing.prefix,
			sender_vkn=outgoing.sender_tax_id,
			sender_alias=outgoing.sender_alias,
			receiver_vkn=outgoing.receiver_tax_id,
			# İzibiz requires the receiver's mailbox; GİB's virtual receiver has a fixed one.
			receiver_alias=outgoing.receiver_alias,
		)

	def find_despatch(self, outgoing: Outgoing) -> str | None:
		"""A failed query stops the send (it might be a second despatch)."""
		rows = IzibizSoapClient.for_company(self.company).despatch_status([outgoing.ettn])
		return next((row["id"] for row in rows if (row.get("uuid") or "").upper() == outgoing.ettn.upper()), None)

	def despatch_status(self, ettn: str) -> Status:
		rows = IzibizSoapClient.for_company(self.company).despatch_status([ettn])
		row = next((r for r in rows if (r.get("uuid") or "").upper() == ettn.upper()), rows[0] if rows else {})
		return Status(
			gib_status(row.get("gib_status_code"), None),
			row.get("gib_status_code"),
			row.get("gib_status_description") or row.get("status_description"),
		)

	def cancel_invoice(self, document_type: str, ettn: str, number: str, note: str | None, emails: list[str]) -> None:
		if document_type != "e-Arşiv":
			frappe.throw(_("İzibiz yalnız e-Arşiv faturasını iptal eder."))
		IzibizSoapClient.for_company(self.company).cancel_earchive(ettn, number, note, emails)

	def email_invoice(self, document_type: str, ettn: str, emails: list[str]) -> None:
		IzibizSoapClient.for_company(self.company).email_earchive(ettn, emails)

	def signed_xml(self, document_type: str, ettn: str) -> bytes | None:
		return IzibizSoapClient.for_company(self.company).signed_xml(document_type, ettn, "OUT")

	def _client(self, outgoing: Outgoing) -> IzibizSoapClient:
		"""The client for a send, while sending through İzibiz is on and the request fits."""
		if not frappe.db.get_value(SETTINGS, self.company, "enabled"):
			frappe.throw(_("{0} için İzibiz gönderimi kapalı.").format(self.company))
		# Base64 makes the content a third larger inside the SOAP request.
		if len(outgoing.xml) * 4 // 3 > REQUEST_SIZE_LIMIT:
			frappe.throw(_("Belge İzibiz'in 5 MB istek sınırını aşıyor; şablonu küçültün."))
		return IzibizSoapClient.for_company(self.company)

	# Receiving (trebelge.received) --------------------------------------------------------------

	def fetch_incoming(self, document_type: str) -> None:
		"""trebelge's "Gelen e-Belgeleri Al": the scheduled fetch, now."""
		from izibiz_erpnext import despatch_receiving, receipt_receiving, receiving

		modules = {"e-Fatura": receiving, "e-İrsaliye": despatch_receiving, "İrsaliye Yanıtı": receipt_receiving}
		if document_type not in modules:
			raise NotImplementedError
		modules[document_type].enqueue_fetch(self.company)

	def answer_invoice(self, ettn: str, answer: str, description: str | None) -> None:
		"""KABUL / RED for a received TICARIFATURA; İzibiz signs and sends the application response."""
		IzibizSoapClient.for_company(self.company).answer_invoice(ettn, answer, description)

	def received_answer(self, document_type: str, ettn: str) -> ReceivedAnswer | None:
		"""The answer given to a received commercial invoice, through ERPNext or İzibiz's portal:
		GetInvoiceStatus tells KABUL / RED (RESPONSE_CODE); GetInvoiceResponse gives the application
		response the company sent, taken only when it names this invoice. An e-İrsaliye's answer
		is not asked here."""
		if document_type != "e-Fatura":
			raise NotImplementedError
		client = IzibizSoapClient.for_company(self.company)
		row = client.invoice_status(ettn)
		answer = ANSWERS.get((row.get("response_code") or "").strip().upper())
		if not answer:
			return None
		found = ReceivedAnswer(answer, row.get("response_description"))
		try:
			for document in client.invoice_responses(ettn, "OUT"):
				response = application_response(document.get("content"), ettn)
				if response:
					found.ettn, found.number, found.answered_on, found.xml = response
					if not found.description:
						found.description = response_description(found.xml)
					break
		except Exception:
			# The answer stands without its document; it is kept when it can be fetched.
			frappe.log_error(title=_("İzibiz uygulama yanıtı alınamadı: {0}").format(ettn))
		return found

	def send_receipt_advice(self, outgoing: Outgoing) -> str:
		"""Our İrsaliye Yanıtı (SendReceiptAdvice); İzibiz numbers it in the series' prefix."""
		return self._client(outgoing).send_receipt(
			outgoing.xml,
			outgoing.ettn,
			outgoing.number,
			outgoing.prefix,
			sender_vkn=outgoing.sender_tax_id,
			sender_alias=outgoing.sender_alias,
			receiver_vkn=outgoing.receiver_tax_id,
		)

	def document_pdf(self, document_type: str, ettn: str, direction: str) -> bytes | None:
		"""İzibiz's own PDF of the document."""
		return IzibizSoapClient.for_company(self.company).document_pdf(document_type, ettn, direction)

	def refetch_incoming(self, document_type: str, start_date):
		"""trebelge's "Gelen e-Belgeleri Yeniden Al" (izibiz_erpnext.refetch)."""
		from izibiz_erpnext.refetch import refetch

		return refetch(self.company, document_type, start_date)

	def fetch_sent(self, document_type: str, start_date, end_date):
		"""trebelge's "Gönderilmiş e-Belgeleri Al ve Eşleştir" (izibiz_erpnext.sent_fetch)."""
		from izibiz_erpnext.sent_fetch import fetch_sent

		return fetch_sent(self.company, document_type, start_date, end_date)

	def sender_aliases(self) -> dict[str, list[str]]:
		"""The company's active GB mailboxes at İzibiz, newest first, per document type."""
		tax_id = (frappe.db.get_value("Company", self.company, "tax_id") or "").strip()
		client = IzibizSoapClient.for_company(self.company)
		found = {}
		for kind, gib_type in GIB_TYPES.items():
			labels = [
				label
				for label in client.check_user(tax_id, gib_type)
				if label["unit"] == "GB" and label["deleted"] != "Y" and label["alias"]
			]
			labels.sort(key=lambda label: label.get("alias_creation_time") or "", reverse=True)
			if labels:
				found[kind] = [label["alias"] for label in labels]
		return found


def _with_buyer_reason(description: str | None, reason: str | None) -> str | None:
	"""GİB's description with the buyer's own reason (RESPONSE_DESCRIPTION) of a KABUL / RED."""
	reason = (reason or "").strip()
	if not reason:
		return description
	return " — ".join(filter(None, (description, _("Alıcı: {0}").format(reason))))


def gib_status(gib_status_code: str | None, response_code: str | None) -> str:
	"""The record's status from GİB's envelope code and the receiver's answer (TICARIFATURA), which
	İzibiz reports in one of the forms of ANSWERS."""
	answer = ANSWERS.get((response_code or "").strip().upper())
	if answer == "KABUL":
		return "Kabul Edildi"
	if answer == "RED":
		return "Reddedildi"
	if not gib_status_code or gib_status_code in GIB_IN_PROGRESS:
		return SENT
	return "Tamamlandı" if gib_status_code == GIB_COMPLETED else "Hata"


def application_response(xml: bytes | None, invoice_ettn: str):
	"""(ETTN, number, issued at, XML) of an ApplicationResponse that answers ``invoice_ettn``, else None."""
	from datetime import datetime

	from lxml import etree

	if not xml:
		return None
	parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=True)
	try:
		root = etree.fromstring(xml, parser)
	except etree.XMLSyntaxError:
		return None
	if etree.QName(root).localname != "ApplicationResponse":
		return None
	answered = root.findtext("cac:DocumentResponse/cac:DocumentReference/cbc:ID", namespaces=NS_UBL) or ""
	if answered.strip().lower() != invoice_ettn.strip().lower():
		return None
	day = (root.findtext("cbc:IssueDate", namespaces=NS_UBL) or "")[:10]
	time = (root.findtext("cbc:IssueTime", namespaces=NS_UBL) or "00:00:00")[:8]
	try:
		issued = datetime.fromisoformat(f"{day}T{time}") if day else None
	except ValueError:
		issued = None
	return (root.findtext("cbc:UUID", namespaces=NS_UBL) or "").strip() or None, root.findtext(
		"cbc:ID", namespaces=NS_UBL
	), issued, xml


def response_description(xml: bytes) -> str | None:
	from lxml import etree

	parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=True)
	return etree.fromstring(xml, parser).findtext(
		"cac:DocumentResponse/cac:Response/cbc:Description", namespaces=NS_UBL
	)
