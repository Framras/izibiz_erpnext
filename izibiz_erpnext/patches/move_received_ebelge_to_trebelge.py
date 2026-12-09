"""İzibiz's received e-Belge records move to trebelge's "TR GIB Gelen e-Belge", named by their ETTN.

Received e-Fatura, e-İrsaliye and İrsaliye Yanıtı are trebelge's (it keeps them whatever the
integrator); İzibiz only delivers them. Nothing may be lost: each record is copied as the database
holds it (no validation; dates, states, links to the UBL TR document and to the ERPNext documents
kept, and the assignment, comment, like and tag columns), with its lines, under its ETTN (unique for
every UBL TR document) as name. Everything that points at it (files, comments, versions, shares,
to-dos, tags and any other dynamic link) is moved to the copy; the list columns and users' list
settings of the old DocTypes are carried over. An answer waiting to be sent is queued again.

A record whose ETTN trebelge already holds (taken again before this ran, or an old duplicate) is not
copied twice: the values the held record lacks are taken from the old one, and what pointed at the
old one is moved to it. So the patch can run again. Before it ends, every old record must be found in
trebelge; otherwise the migration stops (and is rolled back) with the old records untouched. The old
records stay, read-only.
"""

import frappe

from trebelge.migration import (
	CHILD_STANDARD,
	CHUNK,
	STANDARD,
	carry_over_list_settings,
	meta_columns,
	move_references,
	references,
	shared_columns,
)

from izibiz_erpnext.integrator import NAME

NEW = "TR GIB Gelen e-Belge"
NOT_PROCESSED = "İşlenmedi"
# Old DocType -> its lines' DocType, the document type, the new lines' DocType and table field,
# and the old columns that have another name in trebelge.
SOURCES = {
	"Izibiz Gelen E-Fatura": {
		"lines": "Izibiz Gelen E-Fatura Satiri",
		"document_type": "e-Fatura",
		"new_lines": "TR GIB Gelen e-Belge Satiri",
		"table": "lines",
		"renamed": {},
	},
	"Izibiz Gelen E-Irsaliye": {
		"lines": "Izibiz Gelen E-Irsaliye Satiri",
		"document_type": "e-İrsaliye",
		"new_lines": "TR GIB Gelen e-Belge Irsaliye Satiri",
		"table": "despatch_lines",
		"renamed": {"despatch_number": "invoice_number"},
	},
	"Izibiz Gelen Irsaliye Yaniti": {
		"lines": "Izibiz Gelen Irsaliye Yaniti Satiri",
		"document_type": "İrsaliye Yanıtı",
		"new_lines": "TR GIB Gelen e-Belge Yanit Satiri",
		"table": "receipt_lines",
		"renamed": {
			"receipt_number": "invoice_number",
			"sender_name": "supplier_name",
			"despatch_number": "referenced_number",
			"despatch_uuid": "referenced_ettn",
		},
	},
}
# Fields never taken over from an old record into a held one.
OWN = {*STANDARD, "uuid", "document_type", "integrator", "status", "erp_status"}
ANSWERED = ("Kabul Edildi", "Reddedildi", "Yanıt Kuyrukta", "Yanıtlandı")


def execute():
	if not frappe.db.table_exists(NEW):
		return
	refs = references(NEW, *SOURCES)
	moved = []
	for old, source in SOURCES.items():
		if frappe.db.table_exists(old):
			moved += _move(old, source, refs)
			carry_over_list_settings(old, NEW)
	_verify()
	from trebelge.received import requeue_answers

	requeue_answers(moved)


def _move(old: str, source: dict, refs: list) -> list[str]:
	"""Copy or merge every record of ``old``; returns the names of those copied."""
	columns = shared_columns(old, NEW, STANDARD, source["renamed"])
	extra = meta_columns(old, NEW)
	line_columns = shared_columns(source["lines"], source["new_lines"], CHILD_STANDARD)
	held = dict(frappe.get_all(NEW, fields=["uuid", "name"], as_list=True))
	names = frappe.get_all(old, filters={"uuid": ["is", "set"]}, pluck="name", order_by="creation")
	copied = []
	for start in range(0, len(names), CHUNK):
		chunk = names[start : start + CHUNK]
		lines = {}
		for line in frappe.get_all(
			source["lines"], filters={"parent": ["in", chunk], "parenttype": old}, fields=list(line_columns), order_by="idx"
		):
			lines.setdefault(line.parent, []).append(line)
		targets = {}  # old name -> the trebelge record that now stands for it
		for row in frappe.get_all(old, filters={"name": ["in", chunk]}, fields=[*columns, *extra]):
			values = {field: row[column] for column, field in columns.items()}
			values.update(_derived(old, row))
			target = held.get(row.uuid)
			if target:
				_merge(values, target, source, lines.get(row.name, []))
			else:
				target = held[row.uuid] = row.uuid
				_copy(target, values, {c: row[c] for c in extra if row.get(c)}, source, line_columns, lines.get(row.name, []))
				copied.append(target)
			targets[row.name] = target
		move_references(refs, old, NEW, targets)
	return copied


def _derived(old: str, row) -> dict:
	"""Values the old record holds otherwise."""
	if old != "Izibiz Gelen Irsaliye Yaniti":
		return {}
	values = {
		"status": "Okunamadı" if row.get("result") == "Okunamadı" else "Alındı",
		"erp_status": NOT_PROCESSED,
	}
	# The answered e-İrsaliye by its ETTN, when İzibiz did not report it: our sending record of it
	# is found again by that when it moves too.
	if not row.get("despatch_uuid") and frappe.db.has_column(old, "e_irsaliye"):
		sent = frappe.db.get_value(old, row.name, "e_irsaliye")
		if sent and frappe.db.table_exists("Izibiz E-Irsaliye"):
			values["referenced_ettn"] = frappe.db.get_value("Izibiz E-Irsaliye", sent, "uuid")
	return values


def _copy(name: str, values: dict, meta: dict, source: dict, line_columns: dict, lines: list) -> None:
	doc = frappe.get_doc(
		{**values, "doctype": NEW, "name": name, "document_type": source["document_type"], "integrator": NAME}
	)
	doc.db_insert()
	if meta:
		frappe.db.set_value(NEW, name, meta, update_modified=False)
	for line in lines:
		frappe.get_doc(
			{
				**{field: line[column] for column, field in line_columns.items()},
				"doctype": source["new_lines"],
				"parent": name,
				"parenttype": NEW,
				"parentfield": source["table"],
			}
		).db_insert()


def _merge(values: dict, target: str, source: dict, lines: list) -> None:
	"""Into the record that holds the ETTN: what it lacks, and the old record's work."""
	fields = [f for f in values if f not in OWN]
	held = frappe.db.get_value(NEW, target, [*fields, "erp_status", "status"], as_dict=True)
	update = {f: values[f] for f in fields if values.get(f) and not held.get(f)}
	# The old record's work stands: an answer given or an ERPNext document made from it.
	if values.get("erp_status") and (held.erp_status or NOT_PROCESSED) == NOT_PROCESSED:
		update["erp_status"] = values["erp_status"]
	if values.get("status") in ANSWERED and held.status in ("Alındı", "Okunamadı"):
		update["status"] = values["status"]
	if update:
		frappe.db.set_value(NEW, target, update, update_modified=False)
	# The items the user chose on the old lines, where the held record's line of that number has none.
	chosen = {line.line_id: line.item_code for line in lines if line.get("item_code")}
	if not chosen:
		return
	for line in frappe.get_all(
		source["new_lines"], filters={"parent": target, "parenttype": NEW}, fields=["name", "line_id", "item_code"]
	):
		if not line.item_code and chosen.get(line.line_id):
			frappe.db.set_value(source["new_lines"], line.name, "item_code", chosen[line.line_id], update_modified=False)


def _verify() -> None:
	"""Every old record is a trebelge record (the one holding its ETTN)."""
	held = set(frappe.get_all(NEW, pluck="uuid"))
	missing = []
	for old in SOURCES:
		if frappe.db.table_exists(old):
			missing += [row.name for row in frappe.get_all(old, fields=["name", "uuid"]) if row.uuid not in held]
	if missing:
		frappe.throw(
			"{0} gelen e-Belge trebelge'ye taşınamadı ({1}); eski kayıtlar olduğu gibi duruyor.".format(
				len(missing), ", ".join(missing[:10])
			)
		)
