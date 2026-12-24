# Copyright (c) 2026, BWH and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class CrecheConnectThreadDesignation(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		designation: DF.Link
		parent: DF.Data
		parentfield: DF.Data
		parenttype: DF.Data
	# end: auto-generated types

	_DOCTYPE_NAME = "CrecheConnect Thread Designation"


def on_doctype_update():
	frappe.db.add_index("CrecheConnect Thread Designation", ["parenttype", "parent", "designation"])
	frappe.db.add_index("CrecheConnect Thread Designation", ["parenttype", "designation", "parent"])
