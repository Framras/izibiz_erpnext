import json
from pathlib import Path

import frappe
from frappe.tests import IntegrationTestCase

APP = Path(frappe.get_app_path("izibiz_erpnext"))


class TestMenu(IntegrationTestCase):
	def test_the_menu_shows_only_the_connection(self):
		"""e-Belge (trebelge) shows every e-document; İzibiz's own menu holds only its settings."""
		sidebar = json.loads((APP / "izibiz_erpnext/sidebar/izibiz/izibiz.json").read_text())
		targets = {i["link_to"] for i in sidebar["items"] if i["type"] == "Link"}
		self.assertEqual(targets, {"Izibiz", SETTINGS_NAME, COMPANY_SETTINGS_NAME})
		workspace = json.loads((APP / "izibiz_erpnext/workspace/izibiz/izibiz.json").read_text())
		self.assertEqual({s["link_to"] for s in workspace["shortcuts"]}, {SETTINGS_NAME, COMPANY_SETTINGS_NAME})
		self.assertEqual(workspace["links"], [])

	def test_the_rail_opens_the_menu(self):
		dock = json.loads((APP / "dock/izibiz_erpnext/izibiz_erpnext.json").read_text())
		self.assertEqual(dock["mount_on"], "trebelge")
		self.assertIn("Izibiz", [item["link_to"] for item in dock["items"]])

	def test_every_old_list_sends_users_to_the_current_list(self):
		for path in APP.glob("izibiz_erpnext/doctype/izibiz_*/*.json"):
			doctype = json.loads(path.read_text())
			if doctype.get("doctype") != "DocType" or doctype.get("istable") or doctype["name"] in (SETTINGS_NAME, COMPANY_SETTINGS_NAME):
				continue
			with self.subTest(doctype=doctype["name"]):
				script = path.with_name(path.stem + "_list.js")
				self.assertTrue(script.exists(), script.name)
				self.assertIn("Güncel Listeyi Aç", script.read_text())


SETTINGS_NAME = "Izibiz Settings"
COMPANY_SETTINGS_NAME = "Izibiz Company Settings"


class TestOldFields(IntegrationTestCase):
	def test_no_label_is_shared_with_a_trebelge_field(self):
		"""Two columns with one label cannot be told apart in a list (the old status beside trebelge's)."""
		for path in (APP / "izibiz_erpnext" / "custom").glob("*.json"):
			for field in json.loads(path.read_text())["custom_fields"]:
				clash = frappe.get_all(
					"Custom Field",
					filters={"dt": field["dt"], "label": field["label"], "module": "Trebelge"},
					pluck="fieldname",
				)
				with self.subTest(doctype=field["dt"], field=field["fieldname"]):
					self.assertEqual(clash, [])
