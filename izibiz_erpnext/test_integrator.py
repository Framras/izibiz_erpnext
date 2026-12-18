# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from trebelge import integrators

from izibiz_erpnext import integrator
from izibiz_erpnext.izibiz_soap import IzibizSoapClient
from izibiz_erpnext.patches import move_sender_aliases_to_trebelge
from izibiz_erpnext.testing import PASSWORD, USERNAME

SETTINGS = "TR GIB eBelge Company Settings"


def _label(alias, unit="GB", deleted=None, created=None, document_type="INVOICE"):
	return {"alias": alias, "unit": unit, "deleted": deleted, "alias_creation_time": created, "document_type": document_type}


class TestIzibizIntegrator(IntegrationTestCase):
	def setUp(self):
		from izibiz_erpnext.izibiz_erpnext.doctype.izibiz_settings.test_izibiz_settings import fill

		fill()  # example addresses: none is written in the app
		self.company = frappe.db.get_value("Company", {}, "name")
		frappe.db.set_value("Company", self.company, "tax_id", "1234567890")
		settings = (
			frappe.get_doc("Izibiz Company Settings", self.company)
			if frappe.db.exists("Izibiz Company Settings", self.company)
			else frappe.new_doc("Izibiz Company Settings")
		)
		settings.update(
			{
				"company": self.company,
				"enabled": 1,
				"environment": "Test",
				"username": USERNAME,
				"password": PASSWORD,
			}
		)
		settings.save()

	def test_registered_with_trebelge(self):
		self.assertEqual(integrators.integrators().get(integrator.NAME), "izibiz_erpnext.integrator.Izibiz")

	def test_active_gb_mailboxes_newest_first_per_type(self):
		answers = {
			"INVOICE": [
				_label("urn:mail:pk@x", unit="PK"),
				_label("urn:mail:eskigb@x", deleted="Y", created="2020-01-01T00:00:00"),
				_label("urn:mail:gb@x", created="2024-01-01T00:00:00"),
				_label("urn:mail:yenigb@x", created="2026-01-01T00:00:00"),
			],
			"DESPATCHADVICE": [],
		}
		with patch.object(IzibizSoapClient, "check_user", side_effect=lambda tax_id, kind: answers[kind]) as check:
			found = integrator.Izibiz(self.company).sender_aliases()
		self.assertEqual(found, {"e-Fatura": ["urn:mail:yenigb@x", "urn:mail:gb@x"]})
		self.assertEqual(check.call_args_list[0].args, ("1234567890", "INVOICE"))


class TestMoveSenderAliases(IntegrationTestCase):
	def test_old_values_are_copied_and_izibiz_chosen(self):
		company = frappe.db.get_value("Company", {}, "name")
		name = frappe.db.get_value(SETTINGS, {"company": company}) or frappe.get_doc(
			{"doctype": SETTINGS, "company": company}
		).insert(ignore_permissions=True).name
		frappe.db.set_value(
			SETTINGS, name, {"integrator": None, "efatura_sender_alias": "urn:mail:kept@x", "eirsaliye_sender_alias": None}
		)
		old = frappe._dict(name=company, company=company, sender_alias="urn:mail:old@x", despatch_sender_alias="urn:mail:irs@x")
		read = frappe.get_all

		def get_all(doctype, *args, **kwargs):
			return [old] if doctype == "Izibiz Company Settings" else read(doctype, *args, **kwargs)

		with (
			patch.object(move_sender_aliases_to_trebelge.frappe, "get_all", side_effect=get_all),
			patch.object(integrators, "integrators", return_value={"izibiz": "izibiz_erpnext.integrator.Izibiz"}),
		):
			move_sender_aliases_to_trebelge.execute()
		values = frappe.db.get_value(
			SETTINGS, name, ["integrator", "efatura_sender_alias", "eirsaliye_sender_alias"], as_dict=True
		)
		# A value already on trebelge's settings is kept; an empty one takes the old value.
		self.assertEqual(
			(values.integrator, values.efatura_sender_alias, values.eirsaliye_sender_alias),
			("izibiz", "urn:mail:kept@x", "urn:mail:irs@x"),
		)


class TestIntegratorId(IntegrationTestCase):
	def test_the_shown_name_becomes_the_id(self):
		from izibiz_erpnext.patches import integrator_id

		company = frappe.db.get_value("Company", {}, "name")
		name = frappe.db.get_value(SETTINGS, {"company": company}) or frappe.get_doc(
			{"doctype": SETTINGS, "company": company}
		).insert(ignore_permissions=True).name
		frappe.db.set_value(SETTINGS, name, "integrator", "İzibiz")
		integrator_id.execute()
		self.assertEqual(frappe.db.get_value(SETTINGS, name, "integrator"), "izibiz")
		self.assertIn({"value": "izibiz", "label": "İzibiz"}, integrators.integrator_options())

