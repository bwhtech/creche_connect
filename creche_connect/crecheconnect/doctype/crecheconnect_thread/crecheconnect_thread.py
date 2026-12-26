# Copyright (c) 2026, BWH and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.query_builder import DocType
from frappe.utils import get_datetime, now_datetime

from creche_connect import push
from creche_connect.api import (
	attach_media,
	can_see,
	get_member,
	is_admin,
	load_threads,
	notify_audience,
	validate_message,
)

MAX_POLL_OPTIONS = 10


class CrecheConnectThread(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		from creche_connect.crecheconnect.doctype.crecheconnect_thread_designation.crecheconnect_thread_designation import (
			CrecheConnectThreadDesignation,
		)
		from creche_connect.crecheconnect.doctype.crecheconnect_thread_person.crecheconnect_thread_person import (
			CrecheConnectThreadPerson,
		)
		from creche_connect.crecheconnect.doctype.crecheconnect_thread_place.crecheconnect_thread_place import (
			CrecheConnectThreadPlace,
		)
		from creche_connect.crecheconnect.doctype.crecheconnect_thread_tag.crecheconnect_thread_tag import (
			CrecheConnectThreadTag,
		)

		ack_required: DF.Check
		content: DF.TextEditor | None
		designations: DF.TableMultiSelect[CrecheConnectThreadDesignation]
		edited_at: DF.Datetime | None
		last_activity: DF.Datetime | None
		name: DF.Int | None
		people: DF.TableMultiSelect[CrecheConnectThreadPerson]
		places: DF.TableMultiSelect[CrecheConnectThreadPlace]
		reply_count: DF.Int
		reply_policy: DF.Literal["everyone", "posters", "none"]
		tags: DF.TableMultiSelect[CrecheConnectThreadTag]
		title: DF.Data
	# end: auto-generated types

	_DOCTYPE_NAME = "CrecheConnect Thread"

	def validate(self):
		validate_message(self, "content", "title")
		self.validate_poll()

	def validate_poll(self):
		for o in self.poll_options:
			o.option = (o.option or "").strip()
		labels = [o.option.lower() for o in self.poll_options]
		if not labels:
			self.poll_closes_at = None
			return
		if not 2 <= len(labels) <= MAX_POLL_OPTIONS:
			frappe.throw(_("A poll needs between 2 and {0} options").format(MAX_POLL_OPTIONS))
		if len(set(labels)) < len(labels):
			frappe.throw(_("Each poll option must be different"))
		if self.is_new() and self.poll_closes_at and get_datetime(self.poll_closes_at) <= now_datetime():
			frappe.throw(_("Pick a deadline in the future"))

	def before_insert(self):
		if self.creation:
			self.last_activity = self.creation

	def after_insert(self):
		push.queue("thread_created", self.name)

	def on_update(self):
		attach_media(self.name, self.content)
		notify_audience(self.name)

	def on_trash(self):
		Reshare = DocType("CrecheConnect Reshare")
		reshares = frappe.qb.from_(Reshare).select(Reshare.name).where(Reshare.thread == self.name)
		for child in ("CrecheConnect Thread Place", "CrecheConnect Thread Designation"):
			Child = DocType(child)
			frappe.qb.from_(Child).delete().where(Child.parent.isin(reshares)).run()
		Reaction, Reply = DocType("CrecheConnect Reaction"), DocType("CrecheConnect Reply")
		replies = frappe.qb.from_(Reply).select(Reply.name).where(Reply.thread == self.name)
		(
			frappe.qb.from_(Reaction)
			.delete()
			.where(
				(
					(Reaction.reference_doctype == "CrecheConnect Thread")
					& (Reaction.reference_name == str(self.name))
				)
				| (
					(Reaction.reference_doctype == "CrecheConnect Reply")
					& Reaction.reference_name.isin(replies)
				)
			)
			.run()
		)
		for doctype in (
			"CrecheConnect Reply",
			"CrecheConnect Thread Visit",
			"CrecheConnect Acknowledgement",
			"CrecheConnect Poll Vote",
			"CrecheConnect Reshare",
		):
			frappe.db.delete(doctype, {"thread": self.name})


def on_doctype_update():
	frappe.db.add_index("CrecheConnect Thread", ["owner", "last_activity"])
	frappe.db.add_index("CrecheConnect Thread", ["last_activity", "name"])


def has_permission(doc=None, ptype=None, user=None):
	user = user or frappe.session.user
	if is_admin(user):
		return True
	if ptype != "read" or not doc:
		return False
	me = get_member(user)
	if not me:
		return frappe.db.get_value("CrecheConnect Thread", doc.name, "owner") == user
	threads = load_threads({"name": doc.name})
	return bool(threads) and can_see(me, threads[0])
