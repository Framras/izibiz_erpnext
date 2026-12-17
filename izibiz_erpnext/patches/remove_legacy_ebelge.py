"""The old İzibiz e-Belge records go after the update (izibiz_erpnext.legacy): only recorded here;
trebelge's background runner removes them, one per commit, never during migrate."""

from trebelge import background

from izibiz_erpnext.legacy import WORK


def execute():
	background.add(WORK)
