# Copyright (c) 2026, BWH and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class CrecheConnectThreadVisit(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		last_visit: DF.Datetime | None
		thread: DF.Link
		user: DF.Link
	# end: auto-generated types

	_DOCTYPE_NAME = "CrecheConnect Thread Visit"


def on_doctype_update():
	frappe.db.add_index("CrecheConnect Thread Visit", ["user", "thread", "last_visit"])
	frappe.db.add_index("CrecheConnect Thread Visit", ["thread", "last_visit", "user"])
