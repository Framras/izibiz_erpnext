"""İzibiz's sending records move to trebelge's "TR GIB Giden e-Belge", named by their ETTN.

trebelge sends every document through the company's integrator and keeps what it sent; İzibiz only
carries it. Nothing may be lost: each "Izibiz E-Belge" (e-Fatura, e-Arşiv) and "Izibiz E-Irsaliye"
record is copied as the database holds it (no validation; dates, states, numbers, links to the
ERPNext documents and to the kept signed copy, e-mail and export fields, and the assignment,
comment, like and tag columns), under its ETTN as name. A record İzibiz never accepted keeps the
ETTN of its attempts (so it is asked about before it is sent again); one never attempted gets a new
ETTN. Everything that points at it (archive copies, files, comments, versions, shares, ...) is moved
to the copy; the list settings of the old DocTypes are carried over. A received İrsaliye Yanıtı to a
moved e-İrsaliye is linked to it. A document waiting to be sent is queued again in trebelge.

A record whose ETTN trebelge already holds is not copied twice: what pointed at it moves to the held
record. So the patch can run again. Before it ends, every old record must be found in trebelge;
otherwise the migration stops (and is rolled back) with the old records untouched. The old records
stay, read-only.
"""

import uuid

import frappe

from trebelge.migration import STANDARD, carry_over_list_settings, meta_columns, move_references, references, shared_columns

from izibiz_erpnext.integrator import NAME

NEW = "TR GIB Giden e-Belge"
RECEIVED = "TR GIB Gelen e-Belge"
QUEUED = "Kuyrukta"
# Old DocType -> its columns that have another name in trebelge
SOURCES = {
	"Izibiz E-Belge": {
		"channel": "document_type",
		"sent_on": "sent_at",
		"last_checked_on": "checked_at",
		"gib_status_code": "status_code",
	},
	"Izibiz E-Irsaliye": {
		"despatch_number": "invoice_number",
		"sent_on": "sent_at",
		"last_checked_on": "checked_at",
		"gib_status_code": "status_code",
	},
}
# The old record's link to the received İrsaliye Yanıtı names the old received record: it is found
# again from the yanıt (by ETTN) once both have moved.
SKIP = {"uuid", "attempt_ettn", "ubl_invoice", "ubl_despatch", "receipt"}


def execute():
	if not frappe.db.table_exists(NEW):
		return
	refs = references(NEW, *SOURCES)
	moved = []
	for old, renamed in SOURCES.items():
		if frappe.db.table_exists(old):
			moved += _move(old, renamed, refs)
			carry_over_list_settings(old, NEW)
	_verify()
	_link_answers()
	for name in frappe.get_all(NEW, filters={"name": ["in", moved or [""]], "status": QUEUED}, pluck="name"):
		frappe.enqueue("trebelge.sending.process", queue="long", record=name, enqueue_after_commit=True)


def _move(old: str, renamed: dict, refs: list) -> list[str]:
	"""Copy every record of ``old`` that trebelge does not hold yet; returns the names copied."""
	columns = {c: f for c, f in shared_columns(old, NEW, STANDARD, renamed).items() if c not in SKIP}
	extra = meta_columns(old, NEW)
	keys = [c for c in ("uuid", "attempt_ettn") if frappe.db.has_column(old, c)]
	held = set(frappe.get_all(NEW, pluck="name"))
	copied, targets = [], {}
	for row in frappe.get_all(old, fields=list({*columns, *extra, *keys, "name", "modified"}), order_by="creation"):
		ettn = _ettn(old, row)
		targets[row.name] = ettn
		if ettn in held:
			continue
		values = {field: row[column] for column, field in columns.items()}
		if old == "Izibiz E-Irsaliye":
			values["document_type"] = "e-İrsaliye"
		values.update({"doctype": NEW, "name": ettn, "ettn": ettn, "integrator": NAME})
		# Attempted but never accepted: İzibiz may hold it, and is asked before it is sent again.
		if not row.get("uuid") and row.get("attempt_ettn"):
			values["attempted_at"] = row.modified
		frappe.get_doc(values).db_insert()
		meta = {c: row[c] for c in extra if row.get(c)}
		if meta:
			frappe.db.set_value(NEW, ettn, meta, update_modified=False)
		held.add(ettn)
		copied.append(ettn)
	names = list(targets)
	for start in range(0, len(names), 500):
		move_references(refs, old, NEW, {name: targets[name] for name in names[start : start + 500]})
	return copied


def _ettn(old: str, row) -> str:
	"""The record's ETTN: the one İzibiz accepted, else that of its attempts, else a new one (kept on
	the old record, so a second run finds the same)."""
	ettn = (row.get("uuid") or row.get("attempt_ettn") or "").upper()
	if not ettn:
		ettn = str(uuid.uuid4()).upper()
		frappe.db.set_value(old, row.name, "attempt_ettn", ettn, update_modified=False)
	return ettn


def _verify() -> None:
	"""Every old record is a trebelge record (the one holding its ETTN)."""
	held = set(frappe.get_all(NEW, pluck="name"))
	missing = []
	for old in SOURCES:
		if frappe.db.table_exists(old):
			missing += [
				row.name
				for row in frappe.get_all(old, fields=["name", "uuid", "attempt_ettn"])
				if (row.uuid or row.attempt_ettn or "").upper() not in held
			]
	if missing:
		frappe.throw(
			"{0} giden e-Belge trebelge'ye taşınamadı ({1}); eski kayıtlar olduğu gibi duruyor.".format(
				len(missing), ", ".join(missing[:10])
			)
		)


def _link_answers() -> None:
	"""A received İrsaliye Yanıtı and the moved e-İrsaliye it answers, linked both ways (as trebelge
	links a yanıt it receives)."""
	if not frappe.db.table_exists(RECEIVED):
		return
	from trebelge.received import _link_sent_despatch

	for name in frappe.get_all(
		RECEIVED, filters={"document_type": "İrsaliye Yanıtı", "sent_record": ["is", "not set"]}, pluck="name"
	):
		doc = frappe.get_doc(RECEIVED, name)
		_link_sent_despatch(doc)
		if doc.sent_record:
			frappe.db.set_value(
				RECEIVED,
				name,
				{f: doc.get(f) for f in ("sent_record", "delivery_note", "stock_entry", "customer") if doc.meta.has_field(f)},
				update_modified=False,
			)
