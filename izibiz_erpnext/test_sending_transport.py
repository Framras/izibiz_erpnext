"""İzibiz carries what trebelge sends (trebelge.sending): its answers mapped to trebelge's states,
an ETTN it already holds recovered, and its own limits."""

from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import UnitTestCase
from trebelge.integrators import Outgoing

from izibiz_erpnext import integrator


def _outgoing(document_type="e-Fatura", xml=b"<Invoice/>"):
	return Outgoing(
		document_type=document_type,
		profile="TEMELFATURA",
		xml=xml,
		ettn="E1",
		number="ABC2026000000001",
		prefix="ABC",
		sender_tax_id="1",
		sender_alias="urn:mail:gb@x",
		receiver_tax_id="2",
		receiver_alias="urn:mail:pk@y",
	)


class TestStatusMapping(UnitTestCase):
	def test_gib_codes_and_receiver_answer(self):
		for gib, response, expected in (
			("1000", None, "Gönderildi"),
			("-1", None, "Gönderildi"),
			("1220", None, "Gönderildi"),
			("1210", None, "Gönderildi"),
			("1215", None, "Hata"),
			("1300", None, "Tamamlandı"),
			("1163", None, "Hata"),
			("1300", "KABUL", "Kabul Edildi"),
			("1300", "RED", "Reddedildi"),
			("-1", "ACCEPT", "Kabul Edildi"),
			("1300", "REJECT", "Reddedildi"),
			# What İzibiz returns on live (18.12.2026)
			("1300", "ACCEPTED", "Kabul Edildi"),
			("1300", "REJECTED", "Reddedildi"),
			(None, None, "Gönderildi"),
		):
			with self.subTest(gib=gib, response=response):
				self.assertEqual(integrator.gib_status(gib, response), expected)

	def test_earchive_codes(self):
		for code, expected, signed in (
			("110", "Gönderildi", False),
			("120", "Gönderildi", True),
			("130", "Tamamlandı", True),
			("150 - RAPORLANMADAN İPTAL EDİLDİ", "İptal Edildi", False),
			("200", "Hata", False),
			("201", "İptal Edildi", False),
			(None, "Gönderildi", False),
		):
			client = MagicMock()
			client.earchive_status.return_value = [{"status": code, "status_desc": "x"}] if code else []
			with self.subTest(code=code), patch.object(integrator.IzibizSoapClient, "for_company", return_value=client):
				status = integrator.Izibiz("C").invoice_status("e-Arşiv", "EARSIVFATURA", "E1")
				self.assertEqual((status.status, status.signed), (expected, signed))

	def test_export_declaration_comes_back_as_details(self):
		client = MagicMock()
		client.invoice_status.return_value = {"gib_status_code": "1300", "gtb_refno": "R1", "gtb_gcb_tescilno": "G1", "gtb_fiili_ihracat_tarihi": "2026-12-01"}
		with patch.object(integrator.IzibizSoapClient, "for_company", return_value=client):
			status = integrator.Izibiz("C").invoice_status("e-Fatura", "IHRACAT", "E1")
		self.assertEqual(status.status, "Tamamlandı")
		self.assertEqual(status.details, {"gtb_refno": "R1", "gcb_tescil_no": "G1", "fiili_ihracat_tarihi": "2026-12-01"})


class TestSend(UnitTestCase):
	def setUp(self):
		self.client = MagicMock()
		patches = [
			patch.object(integrator.IzibizSoapClient, "for_company", return_value=self.client),
			patch.object(integrator.frappe.db, "get_value", return_value=1),  # sending on
		]
		for p in patches:
			p.start()
			self.addCleanup(p.stop)

	def test_efatura_and_earchive_go_to_their_services(self):
		self.client.send_invoice.return_value = "N1"
		self.client.archive_invoice.return_value = "N2"
		self.assertEqual(integrator.Izibiz("C").send_invoice(_outgoing()), "N1")
		self.assertEqual(self.client.send_invoice.call_args.kwargs["receiver_alias"], "urn:mail:pk@y")
		self.assertEqual(integrator.Izibiz("C").send_invoice(_outgoing("e-Arşiv")), "N2")
		self.assertEqual(self.client.archive_invoice.call_args.args, (b"<Invoice/>", "ABC"))

	def test_an_ettn_izibiz_holds_is_that_invoice(self):
		self.client.send_invoice.side_effect = frappe.ValidationError("Zaten var (10009)")
		self.client.invoice_status.return_value = {"invoice_id": "N9"}
		self.assertEqual(integrator.Izibiz("C").send_invoice(_outgoing()), "N9")
		self.client.send_invoice.side_effect = frappe.ValidationError("Başka hata (10001)")
		with self.assertRaises(frappe.ValidationError):
			integrator.Izibiz("C").send_invoice(_outgoing())

	def test_too_large_or_switched_off_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			integrator.Izibiz("C").send_despatch(_outgoing("e-İrsaliye", b"x" * integrator.REQUEST_SIZE_LIMIT))
		with patch.object(integrator.frappe.db, "get_value", return_value=0), self.assertRaises(frappe.ValidationError):
			integrator.Izibiz("C").send_despatch(_outgoing("e-İrsaliye"))
		self.client.send_despatch.assert_not_called()

	def test_a_despatch_is_found_by_its_ettn(self):
		self.client.despatch_status.return_value = [{"uuid": "e1", "id": "IRS1", "gib_status_code": "1300"}]
		self.assertEqual(integrator.Izibiz("C").find_despatch(_outgoing("e-İrsaliye")), "IRS1")
		self.assertEqual(integrator.Izibiz("C").despatch_status("E1").status, "Tamamlandı")
