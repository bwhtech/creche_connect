# Copyright (c) 2026, BWH and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import strip_html

from creche_connect import push
from creche_connect.api import (
	attach_media,
	delete_media,
	notify_audience,
	refresh_last_activity,
	validate_message,
)


class CrecheConnectReply(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		content: DF.TextEditor
		edited_at: DF.Datetime | None
		name: DF.Int | None
		thread: DF.Link
	# end: auto-generated types

	_DOCTYPE_NAME = "CrecheConnect Reply"

	def validate(self):
		content = self.content or ""
		if not strip_html(content).strip() and not any(t in content for t in ("<img", "<audio", "<video")):
			frappe.throw(_("Write a reply or add a picture, audio or video"))
		validate_message(self, "content")

	def after_insert(self):
		self.update_thread_stats()
		push.queue("reply_created", self.name)

	def on_update(self):
		attach_media(self.thread, self.content)
		notify_audience(self.thread)

	def on_trash(self):
		delete_media(self.thread, self.content, self.owner)
		frappe.db.delete(
			"CrecheConnect Reaction", {"reference_doctype": self.doctype, "reference_name": str(self.name)}
		)
		notify_audience(self.thread)

	def after_delete(self):
		self.update_thread_stats()

	def update_thread_stats(self):
		reply_count = frappe.db.count("CrecheConnect Reply", {"thread": self.thread})
		frappe.db.set_value(
			"CrecheConnect Thread", self.thread, "reply_count", reply_count, update_modified=False
		)
		refresh_last_activity(self.thread)


def on_doctype_update():
	frappe.db.add_index("CrecheConnect Reply", ["thread", "name"])
