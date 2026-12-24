# Copyright (c) 2026, BWH and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class CrecheConnectThreadPlace(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
		place: DF.Link
	# end: auto-generated types

	_DOCTYPE_NAME = "CrecheConnect Thread Place"


def on_doctype_update():
	frappe.db.add_index("CrecheConnect Thread Place", ["parenttype", "place", "parent"])
	frappe.db.add_index("CrecheConnect Thread Place", ["parenttype", "parent", "place"])
