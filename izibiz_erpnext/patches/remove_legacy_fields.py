"""Records the removal of the old fields izibiz_status / izibiz_uuid; trebelge's background runner does
it after the update (izibiz_erpnext.legacy.remove_fields), never during migrate."""

from trebelge import background

from izibiz_erpnext.legacy import FIELDS_WORK


def execute() -> None:
	background.add(FIELDS_WORK)
