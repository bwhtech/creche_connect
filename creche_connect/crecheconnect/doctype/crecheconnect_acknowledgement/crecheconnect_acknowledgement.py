# Copyright (c) 2026, BWH and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class CrecheConnectAcknowledgement(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		thread: DF.Link
		user: DF.Link
	# end: auto-generated types

	_DOCTYPE_NAME = "CrecheConnect Acknowledgement"


def on_doctype_update():
	frappe.db.add_index("CrecheConnect Acknowledgement", ["user", "thread"])
	frappe.db.add_index("CrecheConnect Acknowledgement", ["thread", "user"])
