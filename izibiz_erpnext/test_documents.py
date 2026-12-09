import base64
import io
import zipfile

from frappe.tests import UnitTestCase

from izibiz_erpnext import izibiz_soap

PDF = b"%PDF-1.4 test"  # enough for the request and decoding tests


class TestPdfRequests(UnitTestCase):
	def test_invoice_pdf_needs_read_included(self):
		root = izibiz_soap.invoice_pdf_request("S", "U-1", "IN")
		key = root.find("INVOICE_SEARCH_KEY")
		self.assertEqual(
			[(c.tag, c.text) for c in key],
			[("UUID", "U-1"), ("TYPE", "PDF"), ("READ_INCLUDED", "true"), ("DIRECTION", "IN")],
		)

	def test_despatch_and_receipt_pdf(self):
		for operation in ("GetDespatchAdviceRequest", "GetReceiptAdviceRequest"):
			key = izibiz_soap.despatch_pdf_request("S", operation, "U-2", "OUT").find("SEARCH_KEY")
			self.assertEqual(key.findtext("CONTENT_TYPE"), "PDF")
			self.assertEqual(key.findtext("READ_INCLUDED"), "true")

	def test_pdf_content_plain_zipped_or_not_a_pdf(self):
		buffer = io.BytesIO()
		with zipfile.ZipFile(buffer, "w") as archive:
			archive.writestr("LOG2026000000001.pdf", PDF)
		self.assertEqual(izibiz_soap.pdf_content(base64.b64encode(PDF).decode()), PDF)
		self.assertEqual(izibiz_soap.pdf_content(base64.b64encode(buffer.getvalue()).decode()), PDF)
		self.assertIsNone(izibiz_soap.pdf_content(base64.b64encode(b"<html/>").decode()))
		self.assertIsNone(izibiz_soap.pdf_content(None))


class TestSignedXml(UnitTestCase):
	def test_signed_xml_request_and_decoding(self):
		root = izibiz_soap.invoice_pdf_request("S", "U", "OUT", "XML")
		self.assertEqual(root.find("INVOICE_SEARCH_KEY").findtext("TYPE"), "XML")
		self.assertEqual(izibiz_soap.xml_content(base64.b64encode(b"<Invoice/>").decode()), b"<Invoice/>")
		self.assertIsNone(izibiz_soap.xml_content(base64.b64encode(b"%PDF").decode()))
