"""The old İzibiz e-Belge records go (user, 17 December 2026).

Before trebelge kept every e-Belge, this app kept İzibiz's in its own DocTypes. They were copied to
trebelge (patches move_received_ebelge_to_trebelge, move_sent_ebelge_to_trebelge) and stayed,
read-only. trebelge holds each of them under its ETTN, with its files, comments and links, so the old
records are removed: a patch (remove_legacy_ebelge) only records the work; trebelge's background
runner removes one record per commit after the update (``remove_next``), never during migrate.

A record is removed only when trebelge holds its ETTN ("TR GIB Gelen e-Belge" for a received one,
"TR GIB Giden e-Belge" for a sent one); otherwise it is left and logged, so nothing is lost. Before
removing it, a comment on trebelge's record names it and the ERPNext documents it linked to (an old
record may still point at a cancelled original whose amendment trebelge follows). Frappe keeps a
"Deleted Document" copy of each removed record. The DocTypes themselves go in a later update, once no
record is left.
"""

from __future__ import annotations

import frappe
from frappe import _

WORK = "izibiz_remove_legacy"
RECEIVED, SENT = "TR GIB Gelen e-Belge", "TR GIB Giden e-Belge"
# Old DocType -> (trebelge's record DocType, its ETTN field), in the order they are removed.
LEGACY = {
	"Izibiz Gelen E-Fatura": (RECEIVED, "uuid"),
	"Izibiz Gelen E-Irsaliye": (RECEIVED, "uuid"),
	"Izibiz Gelen Irsaliye Yaniti": (RECEIVED, "uuid"),
	"Izibiz E-Belge": (SENT, "ettn"),
	"Izibiz E-Irsaliye": (SENT, "ettn"),
}
SEPARATOR = "\t"


def remove_next(cursor: str) -> str | None:
	"""trebelge background step: the next old record after ``cursor`` ("<DocType>\\t<name>"), removed
	when trebelge holds it; the new cursor, or None when none is left."""
	doctype, last = cursor.split(SEPARATOR, 1) if cursor else (next(iter(LEGACY)), "")
	doctypes = list(LEGACY)
	for current in doctypes[doctypes.index(doctype) :]:
		if not frappe.db.table_exists(current):
			last = ""
			continue
		names = frappe.get_all(current, filters={"name": [">", last]}, order_by="name asc", limit=1, pluck="name")
		if names:
			remove(current, names[0])
			return f"{current}{SEPARATOR}{names[0]}"
		last = ""
	return None


def remove(doctype: str, name: str) -> bool:
	"""Remove one old record when trebelge holds its ETTN; returns whether it was removed."""
	record_doctype, field = LEGACY[doctype]
	ettn = frappe.db.get_value(doctype, name, "uuid")
	held = frappe.db.get_value(record_doctype, {field: ettn}, "name") if ettn else None
	if not held:
		frappe.log_error(
			title=_("Eski İzibiz kaydı silinmedi: {0}").format(name),
			message=_("{0} {1}: ETTN {2} trebelge'de yok; kayıt bırakıldı.").format(doctype, name, ettn or "-"),
		)
		return False
	frappe.get_doc(record_doctype, held).add_comment("Info", _note(doctype, name))
	frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
	return True


def _note(doctype: str, name: str) -> str:
	"""What the comment keeps: the old record and the ERPNext documents it linked to."""
	meta = frappe.get_meta(doctype)
	links = [df for df in meta.get_link_fields() if df.options not in ("Company", *LEGACY)]
	values = frappe.db.get_value(doctype, name, [df.fieldname for df in links], as_dict=True) if links else {}
	linked = [f"{_(df.label)}: {values.get(df.fieldname)}" for df in links if values and values.get(df.fieldname)]
	text = _("Eski İzibiz kaydı {0} ({1}) silindi; e-Belge bu kayıtta.").format(name, _(doctype))
	return f"{text} {'; '.join(linked)}" if linked else text
