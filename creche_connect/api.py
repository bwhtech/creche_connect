import re
from html import unescape
from pathlib import Path
from typing import Literal

import frappe
from frappe import _
from frappe.query_builder import Case, DocType, Order
from frappe.query_builder.functions import Cast_, Coalesce, Count, Sum
from frappe.rate_limiter import rate_limit
from frappe.utils import cint, escape_html, get_datetime, get_fullname, get_url, now_datetime
from frappe.utils.caching import redis_cache, request_cache
from pypika.terms import ExistsCriterion

Thread = DocType("CrecheConnect Thread")
ThreadPlace = DocType("CrecheConnect Thread Place")
ThreadDesignation = DocType("CrecheConnect Thread Designation")
ThreadPerson = DocType("CrecheConnect Thread Person")
ThreadTag = DocType("CrecheConnect Thread Tag")
Visit = DocType("CrecheConnect Thread Visit")
Acknowledgement = DocType("CrecheConnect Acknowledgement")
Reply = DocType("CrecheConnect Reply")
Reshare = DocType("CrecheConnect Reshare")

FeedFilter = Literal["unread", "ack", "mine", "mentions", "saved"]
MessageDoctype = Literal["CrecheConnect Thread", "CrecheConnect Reply"]
PAGE_SIZE = 30
GROUP_MENTION = "designation:"
MAX_PAGE_SIZE = 300
REPLY_PAGE_SIZE = 50
MAX_CONTENT_LENGTH = 50_000
MAX_RESHARE_NOTE = 500
ADMIN_ROLES = {"System Manager", "CrecheConnect Admin"}
EMOJIS = ["👍", "❤️", "🙏", "🎉", "👏", "😮"]
TAG_COLORS = ["blue", "green", "violet", "red"]
limit_posts = rate_limit(limit=30, seconds=60, ip_based=False, user_based=True)
MEMBER_FIELDS = [
	"user",
	"full_name",
	"designation",
	"place",
	"can_post",
	"user.user_image as image",
	"user.enabled as enabled",
]
ACTIVE_USER = {"user.enabled": 1}
THREAD_FIELDS = [
	"name",
	"title",
	"content",
	"owner",
	"reply_policy",
	"ack_required",
	"last_activity",
	"reply_count",
	"creation",
	"edited_at",
	"poll_multiple",
	"poll_anonymous",
	"poll_closes_at",
]


def is_admin(user: str | None = None) -> bool:
	return bool(ADMIN_ROLES & set(frappe.get_roles(user)))


def admin_only_conditions(user: str | None = None) -> str:
	return "" if is_admin(user) else "1=0"


def get_member(user: str):
	member = frappe.db.get_value("CrecheConnect Member", user, MEMBER_FIELDS, as_dict=True)
	if member:
		member.is_admin = is_admin(user)
	return member


def get_me():
	user = frappe.session.user
	if me := get_member(user):
		return me
	if not is_admin(user):
		frappe.throw(
			_("You are not a CrecheConnect member yet. Ask an admin to add you."), frappe.PermissionError
		)
	return frappe._dict(
		user=user,
		full_name=get_fullname(user),
		designation=None,
		place=None,
		can_post=1,
		image=frappe.db.get_value("User", user, "user_image"),
		is_admin=True,
	)


def thread_url(thread) -> str:
	return f"/c/threads/{thread}"


def audience_of(doc) -> frappe._dict:
	return frappe._dict(
		places=[p.place for p in doc.get("places") or []],
		designations=[d.designation for d in doc.get("designations") or []],
	)


@request_cache
def root_places() -> set[str]:
	return set(frappe.get_all("CrecheConnect Place", filters={"kind": "Country"}, pluck="name"))


def in_place(member_place: str | None, place: str) -> bool:
	member_place = member_place or ""
	return place in root_places() or member_place == place or member_place.startswith(place + "-")


def ancestors(place: str | None) -> list[str]:
	parts = (place or "").split("-") if place else []
	return [*root_places(), *("-".join(parts[: i + 1]) for i in range(len(parts)))]


def matches(member, thread) -> bool:
	return member.user in (thread.people or []) or (
		any(in_place(member.place, p) for p in thread.places)
		and (not thread.designations or member.designation in thread.designations)
	)


def visible_reshares(member, thread) -> list:
	return [(u, r) for u, r in thread.reshares.items() if u == member.user or in_place(member.place, r.place)]


def reshared_to(member, thread) -> str | None:
	return next((u for u, _r in reversed(visible_reshares(member, thread)) if u != member.user), None)


def can_see(me, thread) -> bool:
	return thread.owner == me.user or any(matches(me, x) for x in (thread, *thread.reshares.values()))


def can_reshare(me, thread) -> bool:
	return bool(me.can_post) and thread.owner != me.user and not thread.people


def can_see_resource(me, resource) -> bool:
	return not resource.places or matches(me, resource)


def can_reply(me, thread) -> bool:
	if not can_see(me, thread):
		return False
	if thread.owner == me.user or thread.reply_policy == "everyone":
		return True
	return thread.reply_policy == "posters" and bool(me.can_post)


def can_acknowledge(me, thread) -> bool:
	return bool(thread.ack_required) and thread.owner != me.user and matches(me, thread)


def poll_closed(thread) -> bool:
	return bool(thread.poll_closes_at) and get_datetime(thread.poll_closes_at) <= now_datetime()


def load_polls(names: list) -> dict:
	options = frappe.get_all(
		"CrecheConnect Poll Option",
		filters={"parenttype": "CrecheConnect Thread", "parent": ["in", names]},
		fields=["parent", "name", "option"],
		order_by="idx asc",
	)
	if not options:
		return {}
	votes = group_by(
		frappe.get_all(
			"CrecheConnect Poll Vote",
			filters={"thread": ["in", names], **ACTIVE_USER},
			fields=["option", "user"],
			order_by="creation asc",
		),
		"option",
		"user",
	)
	polls = {}
	for o in options:
		o.votes = votes.get(o.name, [])
		polls.setdefault(o.parent, []).append(o)
	return polls


def serialize_poll(t, options, me) -> dict:
	voters = {u for o in options for u in o.votes}
	return {
		"multiple": bool(t.poll_multiple),
		"anonymous": bool(t.poll_anonymous),
		"closesAt": t.poll_closes_at,
		"closed": poll_closed(t),
		"voterCount": len(voters),
		"voted": me.user in voters,
		"canManage": t.owner == me.user or bool(me.is_admin),
		"options": [
			{
				"id": o.name,
				"label": o.option,
				"count": len(o.votes),
				"mine": me.user in o.votes,
				"voters": [] if t.poll_anonymous else o.votes,
			}
			for o in options
		],
	}


def group_by(rows, key, value):
	out = {}
	for row in rows:
		out.setdefault(row[key], []).append(row[value])
	return out


def reactions_for(doctype: str, names: list) -> dict:
	rows = frappe.get_all(
		"CrecheConnect Reaction",
		filters={"reference_doctype": doctype, "reference_name": ["in", names]},
		fields=["reference_name", "emoji", "user"],
		order_by="creation asc",
	)
	out = {}
	for r in rows:
		out.setdefault(r.reference_name, {}).setdefault(r.emoji, []).append(r.user)
	return out


def load_threads(filters) -> list:
	threads = frappe.get_all(
		"CrecheConnect Thread",
		filters=filters,
		fields=THREAD_FIELDS,
		order_by="last_activity desc, name desc",
	)
	if not threads:
		return []
	for t in threads:
		t.name = str(t.name)
	names = [t.name for t in threads]
	child = {}
	for doctype, field in (
		("CrecheConnect Thread Place", "place"),
		("CrecheConnect Thread Designation", "designation"),
		("CrecheConnect Thread Person", "user"),
		("CrecheConnect Thread Tag", "tag"),
	):
		rows = frappe.get_all(
			doctype,
			filters={
				"parenttype": "CrecheConnect Thread",
				"parent": ["in", names],
				**(ACTIVE_USER if field == "user" else {}),
			},
			fields=["parent", field],
			order_by="idx asc",
		)
		child[field] = group_by(rows, "parent", field)
	reshares = {}
	reshare_rows = frappe.get_all(
		"CrecheConnect Reshare",
		filters={"thread": ["in", names]},
		fields=["name", "thread", "user", "place", "note"],
		order_by="creation asc",
	)
	if reshare_rows:
		reshare_names = [r.name for r in reshare_rows]
		r_places = group_by(
			frappe.get_all(
				"CrecheConnect Thread Place",
				filters={"parenttype": "CrecheConnect Reshare", "parent": ["in", reshare_names]},
				fields=["parent", "place"],
				order_by="idx asc",
			),
			"parent",
			"place",
		)
		r_designations = group_by(
			frappe.get_all(
				"CrecheConnect Thread Designation",
				filters={"parenttype": "CrecheConnect Reshare", "parent": ["in", reshare_names]},
				fields=["parent", "designation"],
				order_by="idx asc",
			),
			"parent",
			"designation",
		)
		for r in reshare_rows:
			r.places = r_places.get(r.name, [])
			r.designations = r_designations.get(r.name, [])
			reshares.setdefault(r.thread, {})[r.user] = r
	for t in threads:
		t.reshares = reshares.get(t.name, {})
		t.places = child["place"].get(t.name, [])
		t.designations = child["designation"].get(t.name, [])
		t.people = child["user"].get(t.name, [])
		t.tags = child["tag"].get(t.name, [])
	return threads


def serialize(threads, me, with_acks: bool = True) -> list:
	if not threads:
		return []
	names = [t.name for t in threads]
	acks = group_by(
		frappe.get_all(
			"CrecheConnect Acknowledgement",
			filters={"thread": ["in", names], **(ACTIVE_USER if with_acks else {"user": me.user})},
			fields=["thread", "user"],
		),
		"thread",
		"user",
	)
	visits = frappe.get_all(
		"CrecheConnect Thread Visit",
		filters={"thread": ["in", names], "user": me.user},
		fields=["thread", "last_visit", "notify", "saved"],
	)
	my_visits = {v.thread: v.last_visit for v in visits}
	my_notify = {v.thread: v.notify for v in visits}
	my_saved = {v.thread for v in visits if v.saved}
	seen_total = dict(
		frappe.qb.from_(Visit)
		.select(Visit.thread, Count("*"))
		.where(Visit.thread.isin(names) & Visit.last_visit.isnotnull())
		.groupby(Visit.thread)
		.run()
	)
	owner_visits = set(
		frappe.get_all(
			"CrecheConnect Thread Visit",
			filters={
				"name": ["in", [f"{t.name}-{t.owner}" for t in threads]],
				"last_visit": ["is", "set"],
			},
			pluck="thread",
		)
	)
	seen = {name: seen_total.get(name, 0) - (1 if name in owner_visits else 0) for name in names}
	reactions = reactions_for("CrecheConnect Thread", names)
	polls = load_polls(names)

	def unread(t):
		if t.owner == me.user and not t.reply_count:
			return False
		last = my_visits.get(t.name)
		return not last or t.last_activity > last

	def needs_ack(t):
		return can_acknowledge(me, t) and me.user not in acks.get(t.name, [])

	return [
		{
			"id": t.name,
			"title": t.title,
			"body": t.content or "",
			"authorId": t.owner,
			"geo": {"places": t.places, "designations": t.designations, "people": t.people},
			"reshares": list(t.reshares),
			"reshareGeos": [
				{"places": r.places, "designations": r.designations} for r in t.reshares.values()
			],
			"resharedBy": reshared_to(me, t),
			"reshareNotes": [{"user": u, "note": r.note} for u, r in visible_reshares(me, t) if r.note],
			"canReshare": can_reshare(me, t),
			"tags": t.tags,
			"policy": t.reply_policy,
			"ackRequired": bool(t.ack_required),
			"acks": acks.get(t.name, []),
			"seenCount": seen.get(t.name, 0),
			"reactions": reactions.get(t.name, {}),
			"createdAt": t.creation,
			"editedAt": t.edited_at,
			"lastActivity": t.last_activity,
			"replyCount": cint(t.reply_count),
			"unread": unread(t),
			"lastVisit": my_visits.get(t.name),
			"notify": my_notify.get(t.name) or "",
			"saved": t.name in my_saved,
			"canReply": can_reply(me, t),
			"needsAck": needs_ack(t),
			"poll": serialize_poll(t, polls[t.name], me) if t.name in polls else None,
		}
		for t in threads
	]


def serialize_reply(r, reactions=None) -> dict:
	return {
		"id": str(r.name),
		"authorId": r.owner,
		"at": r.creation,
		"editedAt": r.edited_at,
		"body": r.content,
		"reactions": reactions or {},
	}


def private_media(content: str | None) -> list[str]:
	return [unescape(url) for url in re.findall(r'src="(/private/files/[^"]+)"', content or "")]


def attach_media(thread: str, content: str | None):
	if urls := private_media(content):
		frappe.db.set_value(
			"File",
			{"file_url": ["in", urls], "owner": frappe.session.user, "attached_to_name": ["is", "not set"]},
			{"attached_to_doctype": "CrecheConnect Thread", "attached_to_name": thread},
		)


def delete_media(thread: str, content: str | None, owner: str):
	if urls := private_media(content):
		for name in frappe.get_all(
			"File",
			filters={
				"attached_to_doctype": "CrecheConnect Thread",
				"attached_to_name": thread,
				"file_url": ["in", urls],
				"owner": owner,
			},
			pluck="name",
		):
			frappe.delete_doc("File", name, ignore_permissions=True)


def check_in_area(me, places: list):
	if me.place and any(p in root_places() or not in_place(p, me.place) for p in places):
		frappe.throw(
			_("You can only post to {0} and places below it").format(frappe.bold(me.place)),
			frappe.PermissionError,
		)


def validate_message(doc, *fields):
	if len(doc.content or "") > MAX_CONTENT_LENGTH:
		frappe.throw(
			_(
				"This message is too long. Shorten it, or add long documents under Resources and link to them."
			),
			title=_("Message too long"),
		)
	if not doc.is_new() and any(doc.has_value_changed(f) for f in fields):
		if doc.owner != frappe.session.user:
			frappe.throw(_("Only the author can edit this message"), frappe.PermissionError)
		doc.edited_at = now_datetime()


def get_visible_thread(name: str, me):
	threads = load_threads({"name": name})
	if not threads:
		frappe.throw(_("This thread was removed"), frappe.DoesNotExistError)
	if not can_see(me, threads[0]):
		frappe.throw(_("You can't see this thread"), frappe.PermissionError)
	return threads[0]


def touch_visit(thread: str, user: str):
	now = now_datetime()
	(
		frappe.qb.into(Visit)
		.columns("name", "thread", "user", "last_visit", "owner", "modified_by", "creation", "modified")
		.insert(f"{thread}-{user}", thread, user, now, user, user, now, now)
		.on_duplicate_key_update(
			Visit.creation, Case().when(Visit.last_visit.isnull(), now).else_(Visit.creation)
		)
		.on_duplicate_key_update(Visit.last_visit, now)
		.on_duplicate_key_update(Visit.modified, now)
		.run()
	)


def audience_users(places: list, designations: list) -> list[str]:
	filters = {**ACTIVE_USER, **({"designation": ["in", designations]} if designations else {})}
	if set(places) & root_places():
		return frappe.get_all("CrecheConnect Member", filters=filters, pluck="user")
	or_filters = [f for p in places for f in (["place", "=", p], ["place", "like", f"{p}-%"])]
	return frappe.get_all("CrecheConnect Member", filters=filters, or_filters=or_filters, pluck="user")


def doc_audience(doc) -> set[str]:
	users = set(audience_users(doc.places, doc.designations)) if doc.places else set()
	if doc.people:
		named = {"user": ["in", doc.people], **ACTIVE_USER}
		users.update(frappe.get_all("CrecheConnect Member", filters=named, pluck="user"))
	return users


def full_audience(thread) -> set[str]:
	return set().union(*(doc_audience(d) for d in (thread, *thread.reshares.values())))


def thread_audience(name: str) -> set[str]:
	return full_audience(load_threads({"name": name})[0])


def refresh_last_activity(thread: str):
	frappe.db.sql(
		"""
		update `tabCrecheConnect Thread` t
		set t.last_activity = greatest(
			t.creation,
			coalesce((select max(creation) from `tabCrecheConnect Reply` where thread = %(thread)s), t.creation),
			coalesce((select max(creation) from `tabCrecheConnect Reshare` where thread = %(thread)s), t.creation)
		)
		where t.name = %(thread)s
		""",
		{"thread": thread},
	)


def notify_audience(thread: str):
	frappe.enqueue(
		"creche_connect.api.send_activity",
		queue="short",
		enqueue_after_commit=True,
		thread=str(thread),
		sender=frappe.session.user,
	)


def send_activity(thread: str, sender: str):
	owner = frappe.db.get_value("CrecheConnect Thread", thread, "owner")
	for user in (thread_audience(thread) | {owner}) - {sender}:
		frappe.publish_realtime("crecheconnect_activity", {"thread": thread}, user=user)


def live_key(thread: str, reply: str | None) -> bytes:
	return frappe.cache.make_key(f"crecheconnect:live:{thread}:{reply or ''}")


def notify_live(thread: str, reply: str | None = None):
	def enqueue_once():
		if frappe.cache.set(  # nosemgrep: frappe-semgrep-rules.rules.frappe-cache-breaks-multitenancy
			live_key(thread, reply), 1, ex=60, nx=True
		):
			frappe.enqueue("creche_connect.api.send_live", queue="short", thread=thread, reply=reply)

	frappe.db.after_commit.add(enqueue_once)


def send_live(thread: str, reply: str | None = None):
	frappe.cache.delete(live_key(thread, reply))
	# Start a fresh snapshot, so changes that skipped the queue before the key was cleared are counted.
	frappe.db.rollback()
	owner = frappe.db.get_value("CrecheConnect Thread", thread, "owner")
	totals = live_totals(thread, reply)
	for user in thread_audience(thread) | {owner}:
		frappe.publish_realtime("crecheconnect_update", totals, user=user)


def live_totals(thread: str, reply: str | None = None) -> dict:
	doctype, name = ("CrecheConnect Reply", reply) if reply else ("CrecheConnect Thread", thread)
	totals = {"thread": thread, "reply": reply, "reactions": reactions_for(doctype, [name]).get(name, {})}
	if not reply and (options := load_polls([thread]).get(thread)):
		poll = serialize_poll(frappe.get_doc("CrecheConnect Thread", thread), options, frappe._dict())
		totals["poll"] = {key: poll[key] for key in ("closed", "closesAt", "voterCount")}
		totals["poll"]["options"] = [{"count": o["count"], "voters": o["voters"]} for o in poll["options"]]
	return totals


@redis_cache(ttl=300)
def _boot_static() -> dict:
	members = frappe.get_all(
		"CrecheConnect Member",
		fields=[*MEMBER_FIELDS, "user.creation as joined", "user.email as email"],
		order_by="full_name asc",
	)
	admins = set(
		frappe.get_all(
			"Has Role",
			filters={
				"parenttype": "User",
				"role": ["in", list(ADMIN_ROLES)],
			},
			pluck="parent",
		)
	)
	for m in members:
		m.is_admin = m.user in admins
	return {
		"members": members,
		"places": frappe.get_all(
			"CrecheConnect Place",
			fields=["name", "place_name", "kind", "parent_place"],
			order_by="name asc",
		),
		"designations": frappe.get_all(
			"CrecheConnect Designation", fields=["name", "seniority", "is_national"], order_by="seniority asc"
		),
		"tags": frappe.get_all("CrecheConnect Tag", fields=["name", "color"], order_by="creation asc"),
		"resources": load_resources(),
		"languages": get_languages(),
	}


def clear_boot_cache(doc=None, method=None):
	_boot_static.clear_cache()
	get_languages.clear_cache()


@frappe.whitelist(methods=["GET"])
def get_boot() -> dict:
	me = get_me()
	static = _boot_static()
	return {
		"me": me,
		"csrf_token": frappe.sessions.get_csrf_token(),
		"members": static["members"],
		"places": static["places"],
		"designations": static["designations"],
		"tags": static["tags"],
		"resources": [r for r in static["resources"] if me.is_admin or can_see_resource(me, r)],
		"emojis": EMOJIS,
		"languages": static["languages"],
	}


def load_resources(filters=None) -> list:
	resources = frappe.get_all(
		"CrecheConnect Resource",
		filters=filters,
		fields=[
			"name",
			"title",
			"kind",
			"description",
			"pinned",
			{"files": ["label", "url"]},
			{"places": ["place"]},
			{"designations": ["designation"]},
		],
		order_by="creation asc",
	)
	for r in resources:
		r.update(audience_of(r))
	return resources


def thread_ids(table, column="parent"):
	query = frappe.qb.from_(table).select(Cast_(table[column], "unsigned"))
	return query.where(table.parenttype == "CrecheConnect Thread") if column == "parent" else query


def thread_key():
	return Cast_(Thread.name, "varchar")


def reshare_ids(table):
	return frappe.qb.from_(table).select(table.parent).where(table.parenttype == "CrecheConnect Reshare")


def audience_filter(me, key, parents):
	designated = parents(ThreadDesignation)
	designation_ok = key.notin(designated)
	if me.designation:
		designation_ok |= key.isin(designated.where(ThreadDesignation.designation == me.designation))
	places = parents(ThreadPlace)
	return key.isin(places.where(ThreadPlace.place.isin(ancestors(me.place) or [""]))) & designation_ok


def in_audience(me):
	reached = (
		frappe.qb.from_(Reshare)
		.select(Cast_(Reshare.thread, "unsigned"))
		.where(audience_filter(me, Reshare.name, reshare_ids))
	)
	named = thread_ids(ThreadPerson).where(ThreadPerson.user == me.user)
	return audience_filter(me, Thread.name, thread_ids) | Thread.name.isin(reached) | Thread.name.isin(named)


def feed_query(me, filter: str | None = None, tag: str | None = None, author: str | None = None):
	query = frappe.qb.from_(Thread)
	if author:
		query = query.where(Thread.owner == author)
	if filter == "mine":
		query = query.where(Thread.owner == me.user)
	else:
		query = query.where((Thread.owner == me.user) | in_audience(me))
	if filter == "unread":
		query = (
			query.left_join(Visit)
			.on((Visit.thread == thread_key()) & (Visit.user == me.user))
			.where(Visit.last_visit.isnull() | (Thread.last_activity > Visit.last_visit))
			.where((Thread.owner != me.user) | (Thread.reply_count > 0))
		)
	elif filter == "ack":
		acked = (
			frappe.qb.from_(Acknowledgement)
			.select(1)
			.where((Acknowledgement.thread == thread_key()) & (Acknowledgement.user == me.user))
		)
		query = query.where(
			(Thread.ack_required == 1) & (Thread.owner != me.user) & ExistsCriterion(acked).negate()
		)
	elif filter == "mentions":
		me_tag, group_tag = f'%data-id="{me.user}"%', f'%data-id="{GROUP_MENTION}{me.designation}"%'

		def mentioned(content):
			return content.like(me_tag) | content.like(group_tag)

		replies = (
			frappe.qb.from_(Reply).select(1).where((Reply.thread == thread_key()) & mentioned(Reply.content))
		)
		query = query.where(mentioned(Thread.content) | ExistsCriterion(replies))
	elif filter == "saved":
		saved = (
			frappe.qb.from_(Visit)
			.select(1)
			.where((Visit.thread == thread_key()) & (Visit.user == me.user) & (Visit.saved == 1))
		)
		query = query.where(ExistsCriterion(saved))
	if tag:
		tagged = (
			frappe.qb.from_(ThreadTag)
			.select(1)
			.where(
				(ThreadTag.parenttype == "CrecheConnect Thread")
				& (ThreadTag.parent == thread_key())
				& (ThreadTag.tag == tag)
			)
		)
		query = query.where(ExistsCriterion(tagged))
	return query


def count(query) -> int:
	return query.select(Count("*")).run()[0][0]


@frappe.whitelist(methods=["GET"])
def get_threads(
	filter: FeedFilter | None = None,
	tag: str | None = None,
	cursor: str | None = None,
	limit: int = PAGE_SIZE,
	author: str | None = None,
) -> dict:
	me = get_me()
	size = min(max(cint(limit) or PAGE_SIZE, 1), MAX_PAGE_SIZE)
	query = (
		feed_query(me, filter, tag, author)
		.select(Thread.name, Thread.last_activity)
		.orderby(Thread.last_activity, order=Order.desc)
		.orderby(Thread.name, order=Order.desc)
		.limit(size + 1)
	)
	if cursor:
		at, _sep, name = cursor.rpartition("|")
		if not at:
			frappe.throw(_("Invalid cursor"))
		query = query.where(
			(Thread.last_activity < at) | ((Thread.last_activity == at) & (Thread.name < cint(name)))
		)
	rows = query.run()
	page = rows[:size]
	threads = load_threads({"name": ["in", [r[0] for r in page]]}) if page else []
	return {
		"threads": serialize(threads, me, with_acks=False),
		"cursor": f"{page[-1][1]}|{page[-1][0]}" if len(rows) > size else None,
	}


@frappe.whitelist(methods=["GET"])
def get_counts(filter: FeedFilter | None = None) -> dict:
	me = get_me()
	tags = (
		feed_query(me, filter)
		.join(ThreadTag)
		.on((ThreadTag.parenttype == "CrecheConnect Thread") & (ThreadTag.parent == thread_key()))
		.select(ThreadTag.tag, Count("*"))
		.groupby(ThreadTag.tag)
		.run()
	)
	unread_cond = (Visit.last_visit.isnull() | (Thread.last_activity > Visit.last_visit)) & (
		(Thread.owner != me.user) | (Thread.reply_count > 0)
	)
	ack_cond = (Thread.ack_required == 1) & (Thread.owner != me.user) & Acknowledgement.name.isnull()
	total_all, unread, ack = (
		feed_query(me)
		.left_join(Visit)
		.on((Visit.thread == thread_key()) & (Visit.user == me.user))
		.left_join(Acknowledgement)
		.on((Acknowledgement.thread == thread_key()) & (Acknowledgement.user == me.user))
		.select(
			Count("*"),
			Coalesce(Sum(Case().when(unread_cond, 1).else_(0)), 0),
			Coalesce(Sum(Case().when(ack_cond, 1).else_(0)), 0),
		)
		.run()[0]
	)
	counts = {"unread": cint(unread), "ack": cint(ack)}
	if not filter:
		total = cint(total_all)
	elif filter in counts:
		total = counts[filter]
	else:
		total = count(feed_query(me, filter))
	return {**counts, "total": total, "tags": dict(tags)}


def load_replies(thread: str, before: int | None = None, limit: int = REPLY_PAGE_SIZE) -> dict:
	filters = {"thread": thread}
	if before:
		filters["name"] = ["<", before]
	replies = frappe.get_all(
		"CrecheConnect Reply",
		filters=filters,
		fields=["name", "owner", "content", "creation", "edited_at"],
		order_by="name desc",
		limit=limit + 1,
	)
	page = replies[:limit][::-1]
	reactions = reactions_for("CrecheConnect Reply", [str(r.name) for r in page]) if page else {}
	return {
		"replies": [serialize_reply(r, reactions.get(str(r.name))) for r in page],
		"hasOlder": len(replies) > limit,
	}


def serialize_with_readers(doc, me) -> dict:
	thread = serialize([doc], me)[0]
	audience = full_audience(doc) - {doc.owner}
	seen = frappe.get_all(
		"CrecheConnect Thread Visit",
		filters={"thread": doc.name, "last_visit": ["is", "set"]},
		pluck="user",
	)
	thread["seenBy"] = [u for u in seen if u in audience]
	thread["acks"] = [u for u in thread["acks"] if u in audience]
	return thread


@frappe.whitelist(methods=["GET"])
def get_thread(name: str) -> dict:
	me = get_me()
	return {**serialize_with_readers(get_visible_thread(name, me), me), **load_replies(name)}


@frappe.whitelist(methods=["GET"])
def get_replies(thread: str, before: int | None = None, limit: int = REPLY_PAGE_SIZE) -> dict:
	get_visible_thread(thread, get_me())
	return load_replies(thread, before, min(max(cint(limit), 1), REPLY_PAGE_SIZE))


@frappe.whitelist(methods=["POST"])
def set_avatar(image: str | None = None):
	user = get_me().user
	preset = re.fullmatch(r"/assets/creche_connect/avatars/\d+\.svg", image or "")
	upload = re.fullmatch(r"/files/[^/]+\.(png|jpe?g|gif|webp)", image or "", re.I)
	if image and not preset and not (upload and frappe.db.exists("File", {"file_url": image, "owner": user})):
		frappe.throw(_("Choose one of the avatars or upload a photo"))
	frappe.db.set_value("User", user, "user_image", image)
	clear_boot_cache()


@frappe.whitelist(methods=["POST"])
def mark_read(name: str):
	me = get_me()
	get_visible_thread(name, me)
	touch_visit(name, me.user)


@frappe.whitelist(methods=["POST"])
def set_notify(name: str, notify: Literal["", "Follow", "Mute"]):
	mark_read(name)
	frappe.db.set_value("CrecheConnect Thread Visit", f"{name}-{frappe.session.user}", "notify", notify)


@frappe.whitelist(methods=["POST"])
def set_saved(name: str, saved: bool):
	me = get_me()
	get_visible_thread(name, me)
	now = now_datetime()
	(
		frappe.qb.into(Visit)
		.columns("name", "thread", "user", "saved", "owner", "modified_by", "creation", "modified")
		.insert(f"{name}-{me.user}", name, me.user, cint(saved), me.user, me.user, now, now)
		.on_duplicate_key_update(Visit.saved, cint(saved))
		.on_duplicate_key_update(Visit.modified, now)
		.run()
	)


@frappe.whitelist(methods=["POST"])
@limit_posts
def create_thread(
	title: str,
	content: str,
	places: list | None = None,
	designations: list | None = None,
	people: list | None = None,
	tags: list | None = None,
	reply_policy: Literal["everyone", "posters", "none"] = "everyone",
	ack_required: bool = False,
	poll_options: list | None = None,
	poll_multiple: bool = False,
	poll_anonymous: bool = False,
	poll_closes_at: str | None = None,
) -> dict:
	me = get_me()
	if not me.can_post:
		frappe.throw(_("You can't start threads"), frappe.PermissionError)
	if not places and not people:
		frappe.throw(_("Pick at least one place"))
	check_in_area(me, places or [])
	tag_names = list(dict.fromkeys(ensure_tag(t) for t in tags or []))
	thread = frappe.get_doc(
		{
			"doctype": "CrecheConnect Thread",
			"title": title.strip(),
			"content": content,
			"places": [{"place": p} for p in places or []],
			"designations": [{"designation": d} for d in designations or []],
			"people": [{"user": u} for u in people or []],
			"tags": [{"tag": t} for t in tag_names],
			"reply_policy": reply_policy,
			"ack_required": cint(ack_required),
			"poll_options": [{"option": o} for o in poll_options or []],
			"poll_multiple": cint(poll_multiple),
			"poll_anonymous": cint(poll_anonymous),
			"poll_closes_at": poll_closes_at,
		}
	).insert(ignore_permissions=True)
	touch_visit(thread.name, me.user)
	return {
		"name": str(thread.name),
		"tags": frappe.get_all(
			"CrecheConnect Tag", filters={"name": ["in", tag_names]}, fields=["name", "color"]
		),
	}


def ensure_tag(name: str) -> str:
	name = name.strip()
	existing = frappe.db.get_value("CrecheConnect Tag", name)
	if existing:
		return existing
	color = TAG_COLORS[frappe.db.count("CrecheConnect Tag") % len(TAG_COLORS)]
	return (
		frappe.get_doc({"doctype": "CrecheConnect Tag", "tag_name": name, "color": color})
		.insert(ignore_permissions=True)
		.name
	)


@frappe.whitelist(methods=["POST"])
@limit_posts
def add_reply(thread: str, content: str) -> dict:
	me = get_me()
	if not can_reply(me, get_visible_thread(thread, me)):
		frappe.throw(_("You can't reply to this thread"), frappe.PermissionError)
	reply = frappe.get_doc({"doctype": "CrecheConnect Reply", "thread": thread, "content": content}).insert(
		ignore_permissions=True
	)
	touch_visit(thread, me.user)
	return serialize_reply(reply)


@frappe.whitelist(methods=["POST"])
def acknowledge(thread: str):
	me = get_me()
	doc = get_visible_thread(thread, me)
	if not can_acknowledge(me, doc):
		frappe.throw(_("This thread doesn't ask you to acknowledge it"))
	frappe.get_doc({"doctype": "CrecheConnect Acknowledgement", "thread": thread, "user": me.user}).insert(
		ignore_permissions=True, ignore_if_duplicate=True
	)
	touch_visit(thread, me.user)


@frappe.whitelist(methods=["POST"])
@limit_posts
def toggle_reshare(
	thread: str,
	note: str | None = None,
	places: list[str] | None = None,
	designations: list[str] | None = None,
) -> dict:
	me = get_me()
	doc = get_visible_thread(thread, me)
	if me.user in doc.reshares:
		frappe.delete_doc("CrecheConnect Reshare", doc.reshares[me.user].name, ignore_permissions=True)
	elif not can_reshare(me, doc):
		frappe.throw(_("You can't reshare this thread"), frappe.PermissionError)
	else:
		check_in_area(me, places or [])
		note = (note or "").strip()
		if len(note) > MAX_RESHARE_NOTE:
			frappe.throw(_("Keep your thoughts under {0} characters").format(MAX_RESHARE_NOTE))
		frappe.get_doc(
			{
				"doctype": "CrecheConnect Reshare",
				"thread": thread,
				"user": me.user,
				"place": me.place or next(iter(root_places())),
				"note": note,
				"places": [{"place": p} for p in places or []],
				"designations": [{"designation": d} for d in designations or []],
			}
		).insert(ignore_permissions=True)
	notify_audience(thread)
	return serialize_with_readers(load_threads({"name": thread})[0], me)


def get_open_poll(thread: str, me, option: str | None = None, manage: bool = False):
	doc = get_visible_thread(thread, me)
	filters = {"parenttype": "CrecheConnect Thread", "parent": thread}
	if option:
		filters["name"] = option
	if not frappe.db.exists("CrecheConnect Poll Option", filters):
		frappe.throw(_("This option is not part of the poll") if option else _("This thread is not a poll"))
	if poll_closed(doc):
		frappe.throw(_("This poll is closed"))
	if manage and doc.owner != me.user and not me.is_admin:
		frappe.throw(_("Only the author or an admin can do this"), frappe.PermissionError)
	return doc


@frappe.whitelist(methods=["POST"])
@limit_posts
def vote(thread: str, option: str):
	me = get_me()
	doc = get_open_poll(thread, me, option)
	key = {"thread": thread, "option": option, "user": me.user}
	if frappe.db.exists("CrecheConnect Poll Vote", key):
		frappe.db.delete("CrecheConnect Poll Vote", key)
	else:
		if not doc.poll_multiple:
			frappe.db.get_value("CrecheConnect Thread", thread, "name", for_update=True)
			frappe.db.delete("CrecheConnect Poll Vote", {"thread": thread, "user": me.user})
		frappe.get_doc({"doctype": "CrecheConnect Poll Vote", **key}).insert(
			ignore_permissions=True, ignore_if_duplicate=True
		)
	touch_visit(thread, me.user)
	notify_live(thread)


@frappe.whitelist(methods=["POST"])
def close_poll(thread: str) -> dict:
	get_open_poll(thread, get_me(), manage=True)
	closes_at = now_datetime()
	frappe.db.set_value("CrecheConnect Thread", thread, "poll_closes_at", closes_at)
	notify_live(thread)
	return {"closesAt": closes_at}


@frappe.whitelist(methods=["POST"])
def remind_poll(thread: str) -> int:
	doc = get_open_poll(thread, get_me(), manage=True)
	if not frappe.cache.set(  # nosemgrep: frappe-semgrep-rules.rules.frappe-cache-breaks-multitenancy
		frappe.cache.make_key(f"crecheconnect:poll-reminder:{thread}"), 1, ex=3600, nx=True
	):
		frappe.throw(_("A reminder was already sent in the last hour"))
	voted = set(frappe.get_all("CrecheConnect Poll Vote", filters={"thread": thread}, pluck="user"))
	pending = sorted(doc_audience(doc) - voted - {doc.owner})
	if not pending:
		return 0
	try:
		frappe.sendmail(
			recipients=pending,
			subject=_("Your vote is needed: {0}").format(doc.title),
			message='{0}<br><br><a href="{1}">{2}</a>'.format(
				_("{0} is waiting for your vote on {1}.").format(
					get_fullname(doc.owner), frappe.bold(escape_html(doc.title))
				),
				get_url(thread_url(thread)),
				_("Open the poll"),
			),
			reference_doctype="CrecheConnect Thread",
			reference_name=thread,
		)
	except Exception:
		frappe.cache.delete_value(f"crecheconnect:poll-reminder:{thread}")
		raise
	return len(pending)


@frappe.whitelist(methods=["POST"])
@limit_posts
def toggle_reaction(doctype: MessageDoctype, name: str, emoji: str):
	if emoji not in EMOJIS:
		frappe.throw(_("Unsupported reaction"))
	me = get_me()
	thread = (
		name
		if doctype == "CrecheConnect Thread"
		else frappe.db.get_value("CrecheConnect Reply", name, "thread")
	)
	get_visible_thread(thread, me)
	mine = {"reference_doctype": doctype, "reference_name": name, "user": me.user}
	had = frappe.db.exists("CrecheConnect Reaction", {**mine, "emoji": emoji})
	frappe.db.delete("CrecheConnect Reaction", mine)
	if not had:
		frappe.get_doc({"doctype": "CrecheConnect Reaction", **mine, "emoji": emoji}).insert(
			ignore_permissions=True
		)
	notify_live(str(thread), name if doctype == "CrecheConnect Reply" else None)


@frappe.whitelist(methods=["POST"])
def update_message(
	doctype: MessageDoctype,
	name: str,
	content: str,
	title: str | None = None,
) -> dict:
	get_me()
	doc = frappe.get_doc(doctype, name)
	if doc.owner != frappe.session.user:
		frappe.throw(_("Only the author can edit this message"), frappe.PermissionError)
	doc.content = content
	if doctype == "CrecheConnect Thread" and title is not None:
		doc.title = title.strip()
	doc.save(ignore_permissions=True)
	return {"title": doc.get("title"), "body": doc.content, "editedAt": doc.edited_at}


@frappe.whitelist(methods=["GET"])
def get_edit_history(doctype: MessageDoctype, name: str) -> list:
	is_thread = doctype == "CrecheConnect Thread"
	fields = ("title", "content") if is_thread else ("content",)
	doc = frappe.db.get_value(
		doctype, name, ["owner", "creation", *fields, *(() if is_thread else ("thread",))], as_dict=True
	)
	if not doc:
		frappe.throw(_("This message was removed"), frappe.DoesNotExistError)
	get_visible_thread(name if is_thread else doc.thread, get_me())
	versions = frappe.get_all(
		"Version",
		filters={"ref_doctype": doctype, "docname": name},
		fields=["owner", "creation", "data"],
		order_by="creation desc",
	)
	current = {f: doc.get(f) for f in fields}

	def snapshot(at, by):
		return {"at": at, "by": by, "title": current.get("title"), "body": current["content"]}

	history = []
	for v in versions:
		changed = {c[0]: c[1] for c in frappe.parse_json(v.data).get("changed", []) if c[0] in fields}
		if changed:
			history.append(snapshot(v.creation, v.owner))
			current.update(changed)
	history.append(snapshot(doc.creation, doc.owner))
	return history


@frappe.whitelist(methods=["POST"])
def delete_message(doctype: MessageDoctype, name: str):
	if frappe.db.get_value(doctype, name, "owner") != frappe.session.user and not get_me().is_admin:
		frappe.throw(_("Only the author or an admin can delete this message"), frappe.PermissionError)
	frappe.delete_doc(doctype, name, ignore_permissions=True)


@redis_cache(ttl=300)
def get_languages() -> list:
	shipped = {po.stem for po in Path(frappe.get_app_path("creche_connect", "locale")).glob("*.po")}
	added = frappe.get_all("Translation", pluck="language", distinct=True)
	return frappe.get_all(
		"Language",
		filters={"name": ["in", ["en", *shipped, *added]]},
		fields=["name", "language_name"],
		order_by="name asc",
	)


@frappe.whitelist(methods=["POST"])
def set_language(language: str):
	if language not in {lang.name for lang in get_languages()}:
		frappe.throw(_("This language is not available"))
	frappe.db.set_value("User", frappe.session.user, "language", language)


def check_can_set_enabled(user: str):
	if user == frappe.session.user:
		frappe.throw(_("You can't disable yourself"), frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def save_member(
	email: str,
	full_name: str,
	designation: str,
	place: str | None = None,
	can_post: bool = False,
	is_new: bool = False,
	enabled: bool | None = None,
) -> dict:
	frappe.only_for(list(ADMIN_ROLES))
	current = frappe.db.get_value(
		"User", {"email": email}, ["name", "first_name", "last_name", "enabled"], as_dict=True
	)
	user = current and current.name
	if user and "System Manager" in frappe.get_roles(user):
		frappe.only_for("System Manager")
	exists = user and frappe.db.exists("CrecheConnect Member", user)
	if is_new and exists:
		frappe.throw(_("{0} is already a member").format(frappe.bold(email)), frappe.DuplicateEntryError)
	first_name, _sep, last_name = full_name.strip().partition(" ")
	values = {"first_name": first_name, "last_name": last_name}
	if enabled is not None:
		values["enabled"] = cint(enabled)
	if not current:
		doc = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				**values,
				"user_type": "Website User",
				"send_welcome_email": 1,
				"redirect_url": "/c",
			}
		)
		user = doc.insert(ignore_permissions=True).name
	elif changed := {f: v for f, v in values.items() if (current[f] or "") != (v or "")}:
		if "enabled" in changed:
			check_can_set_enabled(user)
		frappe.get_doc("User", user).update(changed).save(ignore_permissions=True)
	member = (
		frappe.get_doc("CrecheConnect Member", user)
		if exists
		else frappe.get_doc({"doctype": "CrecheConnect Member", "user": user})
	)
	member.update({"designation": designation, "place": place or None, "can_post": cint(can_post)})
	member.save(ignore_permissions=True)
	saved = get_member(user)
	saved.email = email
	return saved
