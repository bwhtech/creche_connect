from collections import Counter, defaultdict
from typing import Literal

import frappe
from frappe.utils import add_days, get_first_day_of_week, getdate, now_datetime
from frappe.utils.caching import redis_cache

from creche_connect.api import ACTIVE_USER, ADMIN_ROLES, MEMBER_FIELDS, ancestors, load_threads, root_places

PERIODS = {"7d": (7, "day"), "30d": (30, "day"), "90d": (91, "week")}


def rate(part: int, whole: int) -> float:
	return part / whole if whole else 0


def index_members(members) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
	by_place: dict[str, set[str]] = defaultdict(set)
	by_designation: dict[str, set[str]] = defaultdict(set)
	for m in members:
		for p in ancestors(m.place):
			by_place[p].add(m.user)
		if m.designation:
			by_designation[m.designation].add(m.user)
	return by_place, by_designation


def thread_members(t, by_place: dict[str, set[str]], by_designation: dict[str, set[str]]) -> set[str]:
	users = set().union(*(by_place.get(p, ()) for p in t.places))
	if t.designations:
		users &= set().union(*(by_designation.get(d, ()) for d in t.designations))
	if t.people:
		users |= set(t.people).intersection(*(by_place[p] for p in root_places()))
	return users


def window_stats(start, end, by_place, by_designation) -> dict:
	threads = load_threads({"creation": ["between", [start, end]]})
	audience = {t.name: thread_members(t, by_place, by_designation) for t in threads}
	in_threads = {"thread": ["in", list(audience) or [""]]}
	visits = frappe.get_all(
		"CrecheConnect Thread Visit",
		filters={**in_threads, "last_visit": ["is", "set"]},
		fields=["thread", "user", "creation"],
	)
	acks = frappe.get_all("CrecheConnect Acknowledgement", filters=in_threads, fields=["thread", "user"])
	replies = frappe.get_all(
		"CrecheConnect Reply", filters=in_threads, fields=["name", "thread"], as_list=True
	)
	reply_thread = {str(name): thread for name, thread in replies}
	reactions = frappe.get_all(
		"CrecheConnect Reaction",
		filters={
			"reference_name": ["in", [*audience, *reply_thread] or [""]],
			"creation": ["between", [start, end]],
		},
		fields=["reference_doctype", "reference_name", "user"],
	)
	for r in reactions:
		r.thread = (
			r.reference_name
			if r.reference_doctype == "CrecheConnect Thread"
			else reply_thread.get(r.reference_name)
		)
	reactions = [r for r in reactions if r.thread in audience]

	reached = set().union(*audience.values())
	ack_due = [u for t in threads if t.ack_required for u in audience[t.name] - {t.owner}]
	acked = [a.user for a in acks if a.user in audience[a.thread]]
	return {
		"threads": threads,
		"audience": audience,
		"visits": visits,
		"reactions": reactions,
		"reached": reached,
		"seen": {v.user for v in visits if v.user in audience[v.thread]},
		"ack_due": ack_due,
		"acked": acked,
	}


def kpis(stats) -> dict:
	return {
		"threads": len(stats["threads"]),
		"reached": len(stats["reached"]),
		"seenRate": rate(len(stats["seen"]), len(stats["reached"])),
		"ackRate": rate(len(stats["acked"]), len(stats["ack_due"])),
		"ackDue": len(stats["ack_due"]),
		"reactions": len(stats["reactions"]),
	}


def region_of(place: str | None, depth: int) -> str | None:
	parts = (place or "").split("-")
	return "-".join(parts[:depth]) if len(parts) >= depth else None


def region_stats(stats, members, depth: int) -> dict:
	by_user = {m.user: region_of(m.place, depth) for m in members}

	def count(users):
		return Counter(by_user.get(u) for u in users)

	reach, seen = count(stats["reached"]), count(stats["seen"])
	ack_due, acked = count(stats["ack_due"]), count(stats["acked"])
	reactions = count(r.user for r in stats["reactions"])
	threads = Counter(
		code for t in stats["threads"] for code in {by_user[u] for u in stats["audience"][t.name]}
	)
	return {
		code: {
			"reach": reach[code],
			"seenRate": rate(seen[code], reach[code]),
			"ackRate": rate(acked[code], ack_due[code]),
			"ackDue": ack_due[code],
			"reactions": reactions[code],
			"threads": threads[code],
		}
		for code in set(reach) | set(reactions)
		if code
	}


@frappe.whitelist(methods=["GET"])
def get_insights(period: Literal["7d", "30d", "90d"] = "30d") -> dict:
	frappe.only_for(list(ADMIN_ROLES))
	return compute_insights(period)


@redis_cache(ttl=600)
def compute_insights(period: str) -> dict:
	days, step = PERIODS[period]
	end = now_datetime()
	start = add_days(end, -days)
	members = frappe.get_all("CrecheConnect Member", filters=ACTIVE_USER, fields=MEMBER_FIELDS)
	by_place, by_designation = index_members(members)
	current = window_stats(start, end, by_place, by_designation)

	districts = defaultdict(list)
	for code, d in sorted(region_stats(current, members, 2).items(), key=lambda x: (-x[1]["reach"], x[0])):
		districts[region_of(code, 1)].append({"id": code, **d})

	thread_tags = {t.name: t.tags for t in current["threads"]}
	tags = Counter(tag for r in current["reactions"] for tag in thread_tags.get(r.thread, []))
	designation_of = {m.user: m.designation or "National staff" for m in members}
	designations = Counter(designation_of[u] for u in current["reached"])

	def bucket_of(day):
		return day if step == "day" else get_first_day_of_week(day)

	openers, visitors = defaultdict(set), defaultdict(set)
	for v in current["visits"]:
		openers[bucket_of(getdate(v.creation))].add(v.user)
		visitors[v.thread].add(v.user)
	last = bucket_of(getdate(end))
	gap = 1 if step == "day" else 7
	buckets = [add_days(last, -gap * i) for i in reversed(range(days // gap))]

	per_thread = Counter(r.thread for r in current["reactions"])
	top = []
	for t in sorted(current["threads"], key=lambda t: per_thread[t.name], reverse=True)[:5]:
		audience = current["audience"][t.name]
		if per_thread[t.name]:
			top.append(
				{
					"id": t.name,
					"title": t.title,
					"tags": t.tags,
					"reactions": per_thread[t.name],
					"seenRate": rate(len(visitors[t.name] & audience), len(audience)),
				}
			)

	return {
		"kpis": kpis(current),
		"previous": kpis(window_stats(add_days(start, -days), start, by_place, by_designation)),
		"states": region_stats(current, members, 1),
		"districts": districts,
		"topics": [{"tag": tag, "reactions": n} for tag, n in tags.most_common()],
		"designations": [{"name": d, "people": n} for d, n in designations.most_common()],
		"engagement": [{"date": b.strftime("%-d %b"), "people": len(openers[b])} for b in buckets],
		"step": step,
		"topThreads": top,
	}
