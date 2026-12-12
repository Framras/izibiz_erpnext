# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""Re-fetching received documents from İzibiz by day (izibiz_erpnext.refetch)."""

import datetime
from unittest.mock import MagicMock, patch

from frappe.tests import UnitTestCase

from izibiz_erpnext import refetch
from izibiz_erpnext.integrator import Izibiz


class TestRefetch(UnitTestCase):
	def run_refetch(self, days, held=(), failing=(), document_type="e-Fatura"):
		"""``days``: {date: [row, ...]} İzibiz lists; ``held``: UUIDs already stored."""
		client = MagicMock()
		asked = []

		def listed(day):
			asked.append(day)
			return days.get(day, [])

		client.incoming_invoices.side_effect = listed
		client.incoming_despatches.side_effect = listed
		stored = []

		def try_store(store, company, row):
			if row["uuid"] in failing:
				return False
			stored.append((store, row["uuid"]))
			return True

		with (
			patch.object(refetch.IzibizSoapClient, "for_company", return_value=client),
			patch.object(refetch, "today", return_value="2026-12-03"),
			patch.object(refetch, "is_stored", side_effect=lambda uuid: uuid in held),
			patch.object(refetch.receiving, "try_store", side_effect=try_store),
			patch.object(refetch.frappe.db, "commit") as commit,
			patch.object(refetch.frappe, "log_error"),
		):
			result = refetch.refetch("ABC Ltd.", document_type, datetime.date(2026, 12, 1))
		return result, asked, stored, commit

	def row(self, uuid):
		return {"uuid": uuid, "id": uuid, "content": b"<Invoice/>"}

	def test_every_day_to_today_is_asked_and_only_missing_documents_are_stored(self):
		days = {datetime.date(2026, 12, 1): [self.row("A"), self.row("B")], datetime.date(2026, 12, 3): [self.row("C")]}
		result, asked, stored, commit = self.run_refetch(days, held={"B"})
		self.assertEqual(asked, [datetime.date(2026, 12, d) for d in (1, 2, 3)])
		self.assertEqual([uuid for _store, uuid in stored], ["A", "C"])
		self.assertEqual((result.listed, result.added, result.failed, result.incomplete_days), (3, 2, 0, []))
		self.assertEqual(commit.call_count, 3)

	def test_a_full_day_is_reported_and_failures_counted(self):
		full = [self.row(f"U{i}") for i in range(refetch.INCOMING_LIMIT)]
		days = {datetime.date(2026, 12, 2): [*full, {"uuid": "", "content": None}]}
		result, _asked, _stored, _commit = self.run_refetch(days, failing={"U0"})
		self.assertEqual(result.incomplete_days, ["2026-12-02"])
		self.assertEqual((result.added, result.failed), (refetch.INCOMING_LIMIT - 1, 2))

	def test_e_irsaliye_uses_the_despatch_store(self):
		days = {datetime.date(2026, 12, 1): [self.row("D")]}
		_result, _asked, stored, _commit = self.run_refetch(days, document_type="e-İrsaliye")
		self.assertIs(stored[0][0], refetch.despatch_receiving.store)

	def test_the_integrator_offers_both_types_and_calls_the_refetch(self):
		self.assertEqual(Izibiz.incoming_types, ("e-Fatura", "e-İrsaliye"))
		with patch.object(refetch, "refetch", return_value="done") as call:
			self.assertEqual(Izibiz("ABC Ltd.").refetch_incoming("e-Fatura", datetime.date(2026, 12, 1)), "done")
		call.assert_called_once_with("ABC Ltd.", "e-Fatura", datetime.date(2026, 12, 1))
