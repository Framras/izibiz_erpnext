import frappe
from frappe.tests import IntegrationTestCase

from izibiz_erpnext.patches.rename_company_settings import rename
from izibiz_erpnext.testing import PASSWORD

OLD = "Test Izibiz Old Settings"
NEW = "Test Izibiz New Settings"


class TestRenameCompanySettings(IntegrationTestCase):
	def setUp(self):
		self._remove()
		frappe.get_doc(
			{
				"doctype": "DocType",
				"name": OLD,
				"module": "Izibiz ERPNext",
				"custom": 1,
				"autoname": "field:code",
				"fields": [
					{"fieldname": "code", "fieldtype": "Data", "label": "Code", "unique": 1},
					{"fieldname": "password", "fieldtype": "Password", "label": "Password"},
				],
				"permissions": [{"role": "System Manager", "read": 1, "write": 1, "create": 1}],
			}
		).insert()
		frappe.get_doc({"doctype": OLD, "code": "ABC", "password": PASSWORD}).insert()

	def tearDown(self):
		self._remove()

	@staticmethod
	def _remove():
		# a DocType rename renames its table, which the test rollback cannot undo
		for name in (OLD, NEW):
			frappe.delete_doc_if_exists("DocType", name, force=True)
			frappe.db.sql_ddl(f"drop table if exists `tab{name}`")
			frappe.db.delete("__Auth", {"doctype": name})

	def test_records_and_passwords_keep_under_the_new_name(self):
		rename(OLD, NEW)
		self.assertFalse(frappe.db.exists("DocType", OLD))
		self.assertEqual(frappe.get_doc(NEW, "ABC").get_password("password"), PASSWORD)

	def test_runs_once(self):
		rename(OLD, NEW)
		rename(OLD, NEW)  # nothing left to rename
		self.assertTrue(frappe.db.exists(NEW, "ABC"))
