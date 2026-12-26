# Copyright (c) 2026, BWH and Contributors
# See license.txt

from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from creche_connect import api
from creche_connect.insights import compute_insights, get_insights, index_members, window_stats
from creche_connect.search import CrecheConnectSearch, search

EXTRA_TEST_RECORD_DEPENDENCIES = []
IGNORE_TEST_RECORD_DEPENDENCIES = [
	"User",
	"CrecheConnect Place",
	"CrecheConnect Designation",
	"CrecheConnect Tag",
]


def insert(doc: dict):
	return frappe.get_doc(doc).insert(ignore_permissions=True, ignore_if_duplicate=True)


def place(kind: str, code: str, parent: str | None = None) -> str:
	return insert(
		{
			"doctype": "CrecheConnect Place",
			"place_name": code,
			"kind": kind,
			"code": code,
			"parent_place": parent,
		}
	).name


def member(uid: str, designation: str, at: str | None, can_post: bool = False) -> str:
	user = insert(
		{
			"doctype": "User",
			"email": f"{uid}@crecheconnect.test",
			"first_name": uid,
			"user_type": "Website User",
			"send_welcome_email": 0,
		}
	).name
	insert(
		{
			"doctype": "CrecheConnect Member",
			"user": user,
			"designation": designation,
			"place": at,
			"can_post": can_post,
		}
	)
	return user


class IntegrationTestCrecheConnectThread(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		cls.root = frappe.db.get_value("CrecheConnect Place", {"kind": "Country"}) or place("Country", "IN")
		cls.state = place("State", "TX", cls.root)
		cls.district = place("District", "DST", cls.state)
		cls.block = place("Block", "BLK", cls.district)
		cls.other_state = place("State", "TY", cls.root)
		for i, name in enumerate(["Test lead", "Test coordinator", "Test volunteer"]):
			insert({"doctype": "CrecheConnect Designation", "designation_name": name, "seniority": 100 + i})
		cls.lead = member("lead", "Test lead", cls.state, can_post=True)
		cls.coordinator = member("coordinator", "Test coordinator", cls.district, can_post=True)
		cls.volunteer = member("volunteer", "Test volunteer", cls.block)
		cls.outsider = member("outsider", "Test volunteer", cls.other_state)

	def tearDown(self):
		frappe.set_user("Administrator")

	def post(self, user: str, places: list | None = None, **kw) -> str:
		frappe.set_user(user)
		return api.create_thread("Test thread", "<p>Hello</p>", places, **kw)["name"]

	def visible_to(self, user: str) -> set:
		frappe.set_user(user)
		return set(self.feed())

	def feed(self, **filters) -> list:
		ids, cursor = [], None
		while True:
			page = api.get_threads(cursor=cursor, **filters)
			self.assertLessEqual(len(page["threads"]), api.PAGE_SIZE)
			ids += [t["id"] for t in page["threads"]]
			cursor = page["cursor"]
			if not cursor:
				return ids

	def test_thread_reaches_everyone_at_or_below_its_places(self):
		name = self.post(self.lead, [self.district])
		self.assertIn(name, self.visible_to(self.volunteer))
		self.assertIn(name, self.visible_to(self.coordinator))
		self.assertNotIn(name, self.visible_to(self.outsider))

	def test_saved_threads_are_private_and_stay_unread(self):
		name = self.post(self.lead, [self.district])
		frappe.set_user(self.volunteer)
		api.set_saved(name, True)
		self.assertEqual(self.feed(filter="saved"), [name])
		self.assertIn(name, self.feed(filter="unread"))
		frappe.set_user(self.coordinator)
		self.assertNotIn(name, self.feed(filter="saved"))
		frappe.set_user(self.volunteer)
		api.mark_read(name)
		self.assertTrue(api.get_thread(name)["saved"])
		api.set_saved(name, False)
		self.assertEqual(self.feed(filter="saved"), [])
		frappe.set_user(self.outsider)
		self.assertRaises(frappe.PermissionError, api.set_saved, name, True)

	def test_designations_narrow_the_audience(self):
		name = self.post(self.lead, [self.state], designations=["Test coordinator"])
		self.assertIn(name, self.visible_to(self.coordinator))
		self.assertNotIn(name, self.visible_to(self.volunteer))
		self.assertIn(name, self.visible_to(self.lead))

	def test_thread_by_name_reaches_only_those_people_anywhere(self):
		frappe.set_user(self.lead)
		self.assertRaises(frappe.ValidationError, api.create_thread, "x", "<p>x</p>")
		name = self.post(self.coordinator, people=[self.outsider, self.lead], ack_required=True)
		self.assertIn(name, self.visible_to(self.outsider))
		self.assertIn(name, self.visible_to(self.lead))
		self.assertIn(name, self.visible_to(self.coordinator))
		self.assertNotIn(name, self.visible_to(self.volunteer))
		self.assertRaises(frappe.PermissionError, api.get_thread, name)
		self.assertRaises(frappe.PermissionError, api.add_reply, name, "<p>Hi</p>")
		self.assertEqual(api.thread_audience(name), {self.outsider, self.lead})
		frappe.set_user(self.outsider)
		self.assertIn(name, self.feed(filter="ack"))
		api.acknowledge(name)
		api.add_reply(name, "<p>Hi</p>")
		frappe.set_user(self.coordinator)
		thread = api.get_thread(name)
		self.assertEqual(
			thread["geo"], {"places": [], "designations": [], "people": [self.outsider, self.lead]}
		)
		self.assertEqual((thread["seenBy"], thread["acks"]), ([self.outsider], [self.outsider]))

	def test_thread_by_name_cannot_be_reshared(self):
		name = self.post(self.coordinator, people=[self.lead])
		frappe.set_user(self.lead)
		self.assertFalse(api.get_thread(name)["canReshare"])
		self.assertRaises(frappe.PermissionError, api.toggle_reshare, name, places=[self.state])

	def test_thread_by_name_counts_in_insights_without_disabled_people(self):
		name = self.post(self.coordinator, people=[self.outsider, self.volunteer])
		frappe.set_user("Administrator")
		self.addCleanup(frappe.db.set_value, "User", self.volunteer, "enabled", 1)
		frappe.db.set_value("User", self.volunteer, "enabled", 0)
		self.assertEqual(api.thread_audience(name), {self.outsider})
		created = frappe.db.get_value("CrecheConnect Thread", name, "creation")
		members = frappe.get_all("CrecheConnect Member", filters=api.ACTIVE_USER, fields=api.MEMBER_FIELDS)
		audience = window_stats(created, created, *index_members(members))["audience"]
		self.assertEqual(audience[name], {self.outsider})

	def test_hidden_thread_cannot_be_opened(self):
		name = self.post(self.lead, [self.block])
		frappe.set_user(self.outsider)
		self.assertRaises(frappe.PermissionError, api.get_thread, name)

	def test_posting_is_limited_to_posters_and_their_own_area(self):
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.PermissionError, api.create_thread, "x", "<p>x</p>", [self.block])
		frappe.set_user(self.coordinator)
		self.assertRaises(frappe.PermissionError, api.create_thread, "x", "<p>x</p>", [self.other_state])
		self.assertRaises(frappe.PermissionError, api.create_thread, "x", "<p>x</p>", [self.state])

	def test_reply_policies(self):
		leads_only = self.post(self.lead, [self.state], reply_policy="posters")
		announcement = self.post(self.lead, [self.state], reply_policy="none")
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.PermissionError, api.add_reply, leads_only, "<p>hi</p>")
		self.assertRaises(frappe.PermissionError, api.add_reply, announcement, "<p>hi</p>")
		frappe.set_user(self.coordinator)
		api.add_reply(leads_only, "<p>hi</p>")
		self.assertRaises(frappe.PermissionError, api.add_reply, announcement, "<p>hi</p>")

	def test_reshare_boosts_the_thread_in_the_resharers_area_only(self):
		name = self.post(self.lead, [self.state])
		before = frappe.db.get_value("CrecheConnect Thread", name, "last_activity")
		frappe.set_user(self.coordinator)
		self.assertTrue(api.get_thread(name)["canReshare"])
		api.toggle_reshare(name, "  Please read this before Monday  ")
		self.assertGreater(frappe.db.get_value("CrecheConnect Thread", name, "last_activity"), before)
		self.assertIsNone(api.get_thread(name)["resharedBy"])

		frappe.set_user(self.volunteer)
		thread = api.get_thread(name)
		self.assertEqual(thread["resharedBy"], self.coordinator)
		self.assertEqual(
			thread["reshareNotes"], [{"user": self.coordinator, "note": "Please read this before Monday"}]
		)
		self.assertIn("Test thread", thread["title"])
		self.assertRaises(frappe.PermissionError, api.toggle_reshare, name)
		frappe.set_user(self.lead)
		thread = api.get_thread(name)
		self.assertIsNone(thread["resharedBy"])
		self.assertEqual(thread["reshareNotes"], [])

		frappe.set_user(self.coordinator)
		api.toggle_reshare(name)
		frappe.set_user(self.volunteer)
		self.assertIsNone(api.get_thread(name)["resharedBy"])

	def test_undoing_a_reshare_puts_the_thread_back(self):
		older = self.post(self.lead, [self.state])
		newer = self.post(self.lead, [self.state])

		def activity():
			return frappe.db.get_value("CrecheConnect Thread", older, "last_activity")

		def order():
			frappe.set_user(self.volunteer)
			ids = self.feed()
			return [i for i in ids if i in (older, newer)]

		created = activity()
		self.assertEqual(order(), [newer, older])
		frappe.set_user(self.volunteer)
		api.mark_read(older)
		frappe.set_user(self.coordinator)
		api.toggle_reshare(older)
		self.assertGreater(activity(), created)
		self.assertEqual(order(), [older, newer])
		self.assertTrue(api.get_thread(older)["unread"])
		frappe.set_user(self.coordinator)
		api.toggle_reshare(older)
		self.assertEqual(activity(), created)
		self.assertEqual(order(), [newer, older])
		self.assertFalse(api.get_thread(older)["unread"])

	def test_undoing_a_reshare_falls_back_to_latest_reply(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		api.add_reply(name, "<p>hi</p>")
		replied = frappe.db.get_value("CrecheConnect Thread", name, "last_activity")
		frappe.set_user(self.coordinator)
		api.toggle_reshare(name)
		self.assertGreater(frappe.db.get_value("CrecheConnect Thread", name, "last_activity"), replied)
		api.toggle_reshare(name)
		self.assertEqual(frappe.db.get_value("CrecheConnect Thread", name, "last_activity"), replied)

	def test_deleting_a_reply_keeps_a_reshare(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		first = api.add_reply(name, "<p>before reshare</p>")
		frappe.set_user(self.coordinator)
		api.toggle_reshare(name)
		reshared = frappe.db.get_value("CrecheConnect Thread", name, "last_activity")
		frappe.set_user(self.volunteer)
		second = api.add_reply(name, "<p>after reshare</p>")
		self.assertGreater(frappe.db.get_value("CrecheConnect Thread", name, "last_activity"), reshared)
		frappe.set_user("Administrator")
		frappe.delete_doc("CrecheConnect Reply", second["id"])
		self.assertEqual(frappe.db.get_value("CrecheConnect Thread", name, "last_activity"), reshared)
		frappe.delete_doc("CrecheConnect Reply", first["id"])
		self.assertEqual(frappe.db.get_value("CrecheConnect Thread", name, "last_activity"), reshared)

	def test_reshare_keeps_the_thread_audience(self):
		name = self.post(self.lead, [self.state], designations=["Test coordinator"])
		frappe.set_user(self.coordinator)
		api.toggle_reshare(name)
		self.assertNotIn(name, self.visible_to(self.volunteer))
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.PermissionError, api.get_thread, name)

	def test_reshare_to_team_reaches_people_below_the_resharer(self):
		name = self.post(self.lead, [self.state], designations=["Test coordinator"])
		frappe.set_user(self.coordinator)
		api.toggle_reshare(name, places=[self.block], designations=["Test volunteer"])
		self.assertIn(name, self.visible_to(self.volunteer))
		thread = api.get_thread(name)
		self.assertEqual(thread["resharedBy"], self.coordinator)
		self.assertEqual(
			thread["reshareGeos"], [{"places": [self.block], "designations": ["Test volunteer"]}]
		)
		self.assertNotIn(name, self.visible_to(self.outsider))

		frappe.set_user(self.coordinator)
		api.toggle_reshare(name)
		self.assertNotIn(name, self.visible_to(self.volunteer))
		self.assertRaises(frappe.PermissionError, api.get_thread, name)

	def test_reshare_to_team_stays_in_the_resharers_area(self):
		name = self.post(self.lead, [self.state], designations=["Test coordinator"])
		frappe.set_user(self.coordinator)
		for places in ([self.state], [self.other_state]):
			self.assertRaises(frappe.PermissionError, api.toggle_reshare, name, places=places)
		self.assertNotIn(name, self.visible_to(self.volunteer))

	def test_author_cannot_reshare_own_thread(self):
		name = self.post(self.lead, [self.state])
		self.assertRaises(frappe.PermissionError, api.toggle_reshare, name)

	def test_national_reshare_shows_to_everyone(self):
		national = member("national", "Test lead", self.root, can_post=True)
		name = self.post("Administrator", [self.root])
		frappe.set_user(national)
		self.assertTrue(api.get_thread(name)["canReshare"])
		api.toggle_reshare(name)
		frappe.set_user(self.outsider)
		self.assertEqual(api.get_thread(name)["resharedBy"], national)

	def test_one_reaction_per_person(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		api.toggle_reaction("CrecheConnect Thread", name, "👍")
		api.toggle_reaction("CrecheConnect Thread", name, "❤️")
		self.assertEqual(api.get_thread(name)["reactions"], {"❤️": [self.volunteer]})
		api.toggle_reaction("CrecheConnect Thread", name, "❤️")
		self.assertEqual(api.get_thread(name)["reactions"], {})

	def live_updates(self, thread: str, **kw) -> dict:
		with patch("frappe.publish_realtime") as publish, patch.object(frappe.db, "rollback"):
			api.send_live(thread, **kw)
		return {call.kwargs["user"]: call.args[1] for call in publish.call_args_list}

	def test_reactions_are_sent_live_to_the_audience(self):
		name = self.post(self.lead, [self.district])
		reply = api.add_reply(name, "<p>Hi</p>")["id"]
		frappe.set_user(self.volunteer)
		api.toggle_reaction("CrecheConnect Thread", name, "👍")
		api.toggle_reaction("CrecheConnect Reply", reply, "🎉")
		sent = self.live_updates(name)
		self.assertLessEqual({self.lead, self.coordinator, self.volunteer}, set(sent))
		self.assertNotIn(self.outsider, sent)
		self.assertEqual(sent[self.lead]["reactions"], {"👍": [self.volunteer]})
		sent = self.live_updates(name, reply=reply)
		self.assertEqual(sent[self.lead]["reactions"], {"🎉": [self.volunteer]})

	def test_a_burst_of_reactions_queues_one_live_update(self):
		name = self.post(self.lead, [self.district])
		frappe.db.after_commit.reset()
		with patch("frappe.enqueue") as enqueue:
			for emoji in ("👍", "🎉", "👏"):
				api.toggle_reaction("CrecheConnect Thread", name, emoji)
			frappe.db.after_commit.run()
			self.assertEqual(enqueue.call_count, 1)
			self.live_updates(name)
			api.toggle_reaction("CrecheConnect Thread", name, "👍")
			frappe.db.after_commit.run()
			self.assertEqual(enqueue.call_count, 2)
		frappe.cache.delete(api.live_key(name, None))

	def test_acknowledgement_is_recorded_once(self):
		name = self.post(self.lead, [self.state], ack_required=True)
		frappe.set_user(self.volunteer)
		self.assertTrue(api.get_thread(name)["needsAck"])
		api.acknowledge(name)
		api.acknowledge(name)
		self.assertFalse(api.get_thread(name)["needsAck"])
		self.assertEqual(frappe.db.count("CrecheConnect Acknowledgement", {"thread": name}), 1)

	def test_reading_clears_unread_and_counts_as_seen_once(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		self.assertTrue(api.get_thread(name)["unread"])
		api.mark_read(name)
		api.mark_read(name)
		self.assertFalse(api.get_thread(name)["unread"])
		self.assertEqual(api.get_thread(name)["seenBy"], [self.volunteer])

	def test_acknowledging_counts_as_seen(self):
		name = self.post(self.lead, [self.state], ack_required=True)
		frappe.set_user(self.volunteer)
		api.acknowledge(name)
		self.assertEqual(api.get_thread(name)["seenBy"], [self.volunteer])
		self.assertNotIn(name, self.feed(filter="unread"))

	def test_people_who_left_the_audience_stop_counting(self):
		name = self.post(self.lead, [self.district], ack_required=True)
		for user in (self.coordinator, self.volunteer):
			frappe.set_user(user)
			api.acknowledge(name)

		def counted():
			frappe.set_user(self.lead)
			thread = api.get_thread(name)
			return set(thread["seenBy"]), set(thread["acks"])

		def move(to):
			frappe.db.set_value("CrecheConnect Member", {"user": self.volunteer}, "place", to)

		self.addCleanup(move, self.block)
		self.assertEqual(counted(), ({self.coordinator, self.volunteer},) * 2)
		move(self.other_state)
		self.assertEqual(counted(), ({self.coordinator},) * 2)
		move(self.block)
		self.assertEqual(counted(), ({self.coordinator, self.volunteer},) * 2)

	def test_undoing_a_reshare_drops_the_people_it_reached(self):
		name = self.post(self.lead, [self.state], designations=["Test coordinator"])
		frappe.set_user(self.coordinator)
		api.toggle_reshare(name, places=[self.district])
		frappe.set_user(self.volunteer)
		api.mark_read(name)
		frappe.set_user(self.coordinator)
		self.assertEqual(api.get_thread(name)["seenBy"], [self.volunteer])
		self.assertEqual(api.toggle_reshare(name)["seenBy"], [])

	def test_deleting_a_reply_updates_the_thread(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		reply = api.add_reply(name, "<p>hi</p>")
		self.assertEqual(frappe.db.get_value("CrecheConnect Thread", name, "reply_count"), 1)
		frappe.set_user("Administrator")
		frappe.delete_doc("CrecheConnect Reply", reply["id"])
		self.assertEqual(frappe.db.get_value("CrecheConnect Thread", name, "reply_count"), 0)

	def test_feed_pages_through_every_thread_once(self):
		names = {self.post(self.lead, [self.state]) for _ in range(api.PAGE_SIZE + 5)}
		frappe.set_user(self.volunteer)
		seen = self.feed()
		self.assertEqual(len(seen), len(set(seen)))
		self.assertTrue(names <= set(seen))
		self.assertEqual(len(api.get_threads(limit=len(seen))["threads"]), len(seen))

	def test_filters_and_counts_match_the_feed(self):
		read = self.post(self.lead, [self.state])
		unread = self.post(self.lead, [self.state], ack_required=True, tags=["Test tag"])
		frappe.set_user(self.volunteer)
		api.mark_read(read)
		unread_ids = set(self.feed(filter="unread"))
		ack_ids = set(self.feed(filter="ack"))
		tagged_ids = set(self.feed(tag="Test tag"))
		self.assertIn(unread, unread_ids)
		self.assertNotIn(read, unread_ids)
		self.assertIn(unread, ack_ids)
		self.assertEqual(tagged_ids & {read, unread}, {unread})
		counts = api.get_counts()
		self.assertEqual(counts["unread"], len(unread_ids))
		self.assertEqual(counts["ack"], len(ack_ids))
		self.assertEqual(counts["tags"]["Test tag"], len(tagged_ids))
		self.assertEqual(counts["total"], len(self.feed()))
		frappe.set_user(self.lead)
		self.assertIn(read, self.feed(filter="mine"))
		self.assertNotIn(unread, self.feed(filter="unread"))

	def test_author_filter_shows_only_their_visible_threads(self):
		by_lead = self.post(self.lead, [self.state])
		by_coordinator = self.post(self.coordinator, [self.district])
		hidden = self.post("Administrator", [self.other_state])
		frappe.set_user(self.volunteer)
		self.assertEqual(set(self.feed(author=self.lead)) & {by_lead, by_coordinator}, {by_lead})
		self.assertNotIn(hidden, self.feed(author="Administrator"))

	def test_mentions_filter_finds_threads_and_replies_that_mention_you(self):
		mention = f'<p><span class="mention" data-type="mention" data-id="{self.volunteer}" data-label="volunteer">@volunteer</span></p>'
		in_thread = self.post(self.lead, [self.state])
		frappe.set_user(self.lead)
		api.update_message("CrecheConnect Thread", in_thread, mention)
		in_reply = self.post(self.lead, [self.state])
		api.add_reply(in_reply, mention)
		elsewhere = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		mentions = set(self.feed(filter="mentions"))
		self.assertEqual(mentions & {in_thread, in_reply, elsewhere}, {in_thread, in_reply})
		frappe.set_user(self.coordinator)
		self.assertFalse(set(self.feed(filter="mentions")) & {in_thread, in_reply})

	def test_feed_counts_who_has_seen_a_thread(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		api.mark_read(name)
		frappe.set_user(self.coordinator)
		api.set_saved(name, True)
		row = next(t for t in api.get_threads()["threads"] if t["id"] == name)
		self.assertEqual(row["seenCount"], 1)
		self.assertEqual(api.get_thread(name)["seenBy"], [self.volunteer])
		api.mark_read(name)
		row = next(t for t in api.get_threads()["threads"] if t["id"] == name)
		self.assertEqual(row["seenCount"], 2)

	def test_saving_an_unopened_thread_is_not_a_reader_in_insights(self):
		name = self.post(self.lead, [self.state])
		created = frappe.db.get_value("CrecheConnect Thread", name, "creation")

		def seen():
			return window_stats(created, created, {self.state: {self.volunteer}}, {})["seen"]

		frappe.set_user(self.volunteer)
		api.set_saved(name, True)
		self.assertEqual(seen(), set())
		visit = {"thread": name, "user": self.volunteer}
		frappe.db.set_value("CrecheConnect Thread Visit", visit, "creation", "2020-01-01")
		api.mark_read(name)
		self.assertEqual(seen(), {self.volunteer})
		first_read = frappe.db.get_value("CrecheConnect Thread Visit", visit, "creation")
		self.assertGreater(first_read, created)
		api.mark_read(name)
		self.assertEqual(frappe.db.get_value("CrecheConnect Thread Visit", visit, "creation"), first_read)

	def test_replies_load_newest_first_page_then_older(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		ids = [api.add_reply(name, f"<p>{i}</p>")["id"] for i in range(api.REPLY_PAGE_SIZE + 3)]
		thread = api.get_thread(name)
		self.assertEqual([r["id"] for r in thread["replies"]], ids[3:])
		self.assertTrue(thread["hasOlder"])
		older = api.get_replies(name, int(ids[3]))
		self.assertEqual([r["id"] for r in older["replies"]], ids[:3])
		self.assertFalse(older["hasOlder"])
		frappe.set_user(self.outsider)
		self.assertRaises(frappe.PermissionError, api.get_replies, name, int(ids[3]))

	def test_deleting_a_thread_removes_its_activity(self):
		name = self.post(self.lead, [self.state], ack_required=True)
		frappe.set_user(self.volunteer)
		reply = api.add_reply(name, "<p>Hi</p>")
		api.acknowledge(name)
		api.toggle_reaction("CrecheConnect Thread", name, api.EMOJIS[0])
		api.toggle_reaction("CrecheConnect Reply", reply["id"], api.EMOJIS[0])
		frappe.set_user("Administrator")
		frappe.delete_doc("CrecheConnect Thread", name)
		for doctype in ("CrecheConnect Reply", "CrecheConnect Thread Visit", "CrecheConnect Acknowledgement"):
			self.assertFalse(frappe.db.exists(doctype, {"thread": name}))
		self.assertFalse(
			frappe.db.exists("CrecheConnect Reaction", {"reference_name": ["in", [name, reply["id"]]]})
		)

	def test_deleting_a_thread_removes_its_reshare_audience(self):
		name = self.post(self.lead, [self.state], designations=["Test coordinator"])
		frappe.set_user(self.coordinator)
		api.toggle_reshare(name, places=[self.block], designations=["Test volunteer"])
		reshare = frappe.db.get_value("CrecheConnect Reshare", {"thread": name})
		frappe.set_user("Administrator")
		frappe.delete_doc("CrecheConnect Thread", name)
		for doctype in ("CrecheConnect Thread Place", "CrecheConnect Thread Designation"):
			self.assertFalse(frappe.db.exists(doctype, {"parent": reshare}))

	def test_author_cannot_acknowledge_own_thread(self):
		name = self.post(self.lead, [self.state], ack_required=True)
		self.assertRaises(frappe.ValidationError, api.acknowledge, name)

	def test_malformed_cursor_is_rejected(self):
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.ValidationError, api.get_threads, cursor="garbage")

	def test_overlong_messages_are_rejected(self):
		name = self.post(self.lead, [self.state])
		too_long = "<p>" + "a" * api.MAX_CONTENT_LENGTH + "</p>"
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.ValidationError, api.add_reply, name, too_long)
		frappe.set_user(self.lead)
		self.assertRaises(frappe.ValidationError, api.create_thread, "Long", too_long, [self.state])

	def test_removed_thread_says_so(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user("Administrator")
		frappe.delete_doc("CrecheConnect Thread", name)
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.DoesNotExistError, api.get_thread, name)
		self.assertRaises(frappe.DoesNotExistError, api.add_reply, name, "<p>Hi</p>")

	def test_only_the_author_can_edit(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		reply = api.add_reply(name, "<p>hi</p>")["id"]
		self.assertRaises(
			frappe.PermissionError, api.update_message, "CrecheConnect Thread", name, "<p>x</p>"
		)
		api.update_message("CrecheConnect Reply", reply, "<p>edited</p>")
		frappe.set_user(self.lead)
		self.assertRaises(
			frappe.PermissionError, api.update_message, "CrecheConnect Reply", reply, "<p>x</p>"
		)
		self.assertEqual(
			api.update_message("CrecheConnect Thread", name, "<p>new</p>", " New title ")["title"],
			"New title",
		)
		frappe.set_user(self.outsider)
		self.assertRaises(
			frappe.PermissionError, api.update_message, "CrecheConnect Thread", name, "<p>new</p>"
		)
		frappe.set_user(self.lead)
		self.assertRaises(
			frappe.ValidationError, api.update_message, "CrecheConnect Thread", name, "<p>x</p>", " "
		)
		frappe.set_user("Administrator")
		self.assertRaises(
			frappe.PermissionError, api.update_message, "CrecheConnect Reply", reply, "<p>by admin</p>"
		)
		desk = frappe.get_doc("CrecheConnect Thread", name)
		self.assertRaises(frappe.PermissionError, desk.update({"content": "<p>by admin</p>"}).save)
		frappe.get_doc("CrecheConnect Thread", name).update({"reply_policy": "posters"}).save()
		self.assertEqual(frappe.db.get_value("CrecheConnect Reply", reply, "content"), "<p>edited</p>")

	def test_edit_history_shows_every_version_to_the_audience(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.lead)
		original = frappe.db.get_value("CrecheConnect Thread", name, ["title", "content"], as_dict=True)
		with patch.object(frappe, "in_test", False):
			api.update_message("CrecheConnect Thread", name, "<p>second</p>")
			api.update_message("CrecheConnect Thread", name, "<p>second</p>", "Renamed")
		history = api.get_edit_history("CrecheConnect Thread", name)
		self.assertEqual(
			[(h["title"], h["body"]) for h in history],
			[
				("Renamed", "<p>second</p>"),
				(original.title, "<p>second</p>"),
				(original.title, original.content),
			],
		)
		frappe.set_user(self.volunteer)
		self.assertEqual(len(api.get_edit_history("CrecheConnect Thread", name)), 3)
		reply = api.add_reply(name, "<p>hi</p>")["id"]
		self.assertEqual(len(api.get_edit_history("CrecheConnect Reply", reply)), 1)
		frappe.set_user(self.outsider)
		self.assertRaises(frappe.PermissionError, api.get_edit_history, "CrecheConnect Thread", name)
		self.assertRaises(frappe.PermissionError, api.get_edit_history, "CrecheConnect Reply", reply)

	def test_edits_are_capped_like_new_messages(self):
		name = self.post(self.lead, [self.state])
		too_long = "<p>" + "a" * api.MAX_CONTENT_LENGTH + "</p>"
		self.assertRaises(frappe.ValidationError, api.update_message, "CrecheConnect Thread", name, too_long)

	def test_author_and_admin_can_delete_others_cannot(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		reply = api.add_reply(name, "<p>hi</p>")["id"]
		api.toggle_reaction("CrecheConnect Reply", reply, api.EMOJIS[0])
		self.assertRaises(frappe.PermissionError, api.delete_message, "CrecheConnect Thread", name)
		frappe.set_user(self.coordinator)
		self.assertRaises(frappe.PermissionError, api.delete_message, "CrecheConnect Reply", reply)
		frappe.set_user(self.volunteer)
		api.delete_message("CrecheConnect Reply", reply)
		self.assertFalse(frappe.db.exists("CrecheConnect Reaction", {"reference_name": reply}))
		self.assertEqual(frappe.db.get_value("CrecheConnect Thread", name, "reply_count"), 0)
		frappe.set_user("Administrator")
		api.delete_message("CrecheConnect Thread", name)
		self.assertFalse(frappe.db.exists("CrecheConnect Thread", name))

	def test_saving_a_member_without_renaming_keeps_them_logged_in(self):
		insert({"doctype": "Role", "role_name": "Test Desk Role", "desk_access": 1})
		insert(
			{
				"doctype": "Has Role",
				"parent": self.volunteer,
				"parenttype": "User",
				"parentfield": "roles",
				"role": "Test Desk Role",
			}
		)
		frappe.db.sql(
			"insert into tabSessions (user, sid, sessiondata, ipaddress, lastupdate, status) values (%s, %s, '{}', '127.0.0.1', now(), 'Active')",
			(self.volunteer, frappe.generate_hash(length=20)),
		)
		api.save_member("volunteer@crecheconnect.test", "volunteer", "Test volunteer", self.block)
		self.assertEqual(frappe.db.get_value("User", self.volunteer, "user_type"), "Website User")
		self.assertEqual(frappe.db.count("Sessions", {"user": self.volunteer}), 1)
		frappe.db.delete("Has Role", {"parent": self.volunteer, "role": "Test Desk Role"})
		frappe.db.delete("Sessions", {"user": self.volunteer})

	def test_renaming_a_member_updates_their_user(self):
		api.save_member("outsider@crecheconnect.test", "Out Sider", "Test volunteer", self.other_state)
		self.assertEqual(frappe.db.get_value("User", self.outsider, "full_name"), "Out Sider")
		api.save_member("outsider@crecheconnect.test", "outsider", "Test volunteer", self.other_state)

	def test_new_member_is_emailed_a_link_to_set_a_password(self):
		email = f"{frappe.generate_hash(length=8)}@crecheconnect.test"
		with patch("frappe.sendmail") as sendmail:
			added = api.save_member(email, "New Member", "Test volunteer", self.block, is_new=True)
			renamed = api.save_member(email, "Renamed Member", "Test volunteer", self.block)
		sendmail.assert_called_once()
		self.assertEqual(sendmail.call_args.kwargs["recipients"], email)
		self.assertIn("/update-password?key=", sendmail.call_args.kwargs["args"]["link"])
		self.assertEqual(frappe.db.get_value("User", added.user, "redirect_url"), "/c")
		self.assertEqual((renamed.user, renamed.email), (added.user, email))

	def test_members_get_member_emails(self):
		frappe.set_user(self.volunteer)
		self.assertTrue(all(m.email for m in api.get_boot()["members"]))

	def set_enabled(self, user: str, enabled: bool):
		m = api.get_member(user)
		email = frappe.db.get_value("User", user, "email")
		api.save_member(email, m.full_name, m.designation, m.place, m.can_post, enabled=enabled)

	def disable(self, user: str):
		self.addCleanup(self.set_enabled, user, True)
		self.set_enabled(user, False)

	def test_disabled_member_stops_counting_until_enabled_again(self):
		name = self.post(self.lead, [self.district], ack_required=True, poll_options=["a", "b"])
		option = api.get_thread(name)["poll"]["options"][0]["id"]
		frappe.set_user(self.coordinator)
		api.mark_read(name)
		api.acknowledge(name)
		api.vote(name, option)

		def counted():
			frappe.set_user(self.lead)
			thread = api.get_thread(name)
			members = {m.user: m.enabled for m in api.get_boot()["members"]}
			frappe.set_user("Administrator")
			compute_insights.clear_cache()
			reached = get_insights("7d")["kpis"]["reached"]
			in_audience = self.coordinator in api.thread_audience(name)
			people = thread["acks"], thread["seenBy"], thread["poll"]["options"][0]["voters"]
			return in_audience, people, members[self.coordinator], reached

		before = counted()
		self.assertEqual(before[:3], (True, ([self.coordinator],) * 3, 1))
		frappe.set_user("Administrator")
		self.disable(self.coordinator)
		self.assertEqual(counted(), (False, ([], [], []), 0, before[3] - 1))
		self.set_enabled(self.coordinator, True)
		self.assertEqual(counted(), before)

	def test_saving_without_enabled_keeps_a_member_disabled(self):
		self.disable(self.outsider)
		api.save_member("outsider@crecheconnect.test", "outsider", "Test volunteer", self.other_state)
		self.assertFalse(api.get_member(self.outsider).enabled)

	def test_who_can_disable_a_member(self):
		frappe.set_user(self.lead)
		self.assertRaises(frappe.PermissionError, self.set_enabled, self.outsider, False)
		frappe.set_user("Administrator")
		for user, role in ((self.lead, "CrecheConnect Admin"), (self.coordinator, "System Manager")):
			frappe.get_doc("User", user).add_roles(role)
			self.addCleanup(lambda u=user, r=role: frappe.get_doc("User", u).remove_roles(r))
		frappe.set_user(self.lead)
		self.assertRaises(frappe.PermissionError, self.set_enabled, self.lead, False)
		self.assertRaises(frappe.PermissionError, self.set_enabled, self.coordinator, False)
		self.assertRaises(
			frappe.PermissionError,
			api.save_member,
			"coordinator@crecheconnect.test",
			"Renamed",
			"Test coordinator",
			self.district,
		)
		self.set_enabled(self.outsider, False)
		self.assertFalse(api.get_member(self.outsider).enabled)
		frappe.set_user(self.coordinator)
		self.set_enabled(self.outsider, True)
		self.assertTrue(api.get_member(self.outsider).enabled)

	def test_edits_are_marked(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		reply = api.add_reply(name, "<p>first</p>")
		self.assertIsNone(reply["editedAt"])
		self.assertIsNone(api.update_message("CrecheConnect Reply", reply["id"], "<p>first</p>")["editedAt"])
		thread = api.get_thread(name)
		self.assertIsNone(thread["editedAt"])
		self.assertIsNone(thread["replies"][0]["editedAt"])
		self.assertIsNotNone(
			api.update_message("CrecheConnect Reply", reply["id"], "<p>second</p>")["editedAt"]
		)
		frappe.set_user("Administrator")
		frappe.get_doc("CrecheConnect Thread", name).update({"reply_policy": "posters"}).save()
		frappe.set_user(self.lead)
		self.assertIsNone(api.get_thread(name)["editedAt"])
		api.update_message("CrecheConnect Thread", name, "<p>changed</p>")
		thread = api.get_thread(name)
		self.assertIsNotNone(thread["editedAt"])
		self.assertIsNotNone(thread["replies"][0]["editedAt"])

	def test_search_only_finds_threads_in_your_feed(self):
		thread = self.post(self.lead, [self.block])
		frappe.set_user(self.lead)
		api.add_reply(thread, "<p>Zebracrossing drill on Monday</p>")
		CrecheConnectSearch().build_index()
		frappe.set_user(self.volunteer)
		self.assertEqual({r["thread"] for r in search("zebracrossing")["results"]}, {str(thread)})
		self.assertEqual({r["thread"] for r in search("ze")["results"]}, {str(thread)})
		elsewhere = frappe.db.get_value("CrecheConnect Member", self.outsider, "place")
		self.assertEqual(len(search("zebracrossing", places=[self.district])["results"]), 1)
		self.assertEqual(search("zebracrossing", places=[elsewhere])["results"], [])
		self.assertEqual(len(search("zebracrossing", days=7)["results"]), 1)
		frappe.db.set_value("CrecheConnect Thread", thread, "last_activity", frappe.utils.add_days(None, -60))
		self.assertEqual(search("zebracrossing", days=30)["results"], [])
		self.assertEqual(search("zebracrossing", authors=[self.volunteer])["results"], [])
		self.assertEqual(search("zebracrossing", tags=["No such topic"])["results"], [])
		frappe.set_user(self.outsider)
		self.assertEqual(search("zebracrossing")["results"], [])

	def poll(self, **kw) -> str:
		return self.post(self.lead, [self.district], poll_options=["Monday", "Wednesday", "Friday"], **kw)

	def poll_of(self, user: str, thread: str) -> dict:
		frappe.set_user(user)
		return api.get_thread(thread)["poll"]

	def vote(self, user: str, thread: str, label: str):
		option = next(o["id"] for o in self.poll_of(user, thread)["options"] if o["label"] == label)
		api.vote(thread, option)

	def counts(self, poll: dict) -> dict:
		return {o["label"]: o["count"] for o in poll["options"]}

	def test_poll_needs_two_to_ten_different_options(self):
		frappe.set_user(self.lead)
		for options in (["Only one"], [str(i) for i in range(11)], ["Monday", " monday "]):
			self.assertRaises(
				frappe.ValidationError, api.create_thread, "x", "<p>x</p>", [self.block], poll_options=options
			)
		self.assertRaises(
			frappe.ValidationError,
			api.create_thread,
			"x",
			"<p>x</p>",
			[self.block],
			poll_options=["a", "b"],
			poll_closes_at="2000-01-01 00:00:00",
		)
		self.assertIsNone(self.poll_of(self.lead, self.post(self.lead, [self.block])))

	def test_voting_counts_as_seen(self):
		thread = self.poll()
		self.vote(self.volunteer, thread, "Monday")
		self.assertEqual(api.get_thread(thread)["seenBy"], [self.volunteer])
		self.assertFalse(api.get_thread(thread)["unread"])

	def test_voting_again_removes_the_vote(self):
		thread = self.poll()
		self.vote(self.volunteer, thread, "Monday")
		poll = self.poll_of(self.coordinator, thread)
		self.assertEqual(self.counts(poll)["Monday"], 1)
		self.assertEqual(poll["options"][0]["voters"], [self.volunteer])
		self.assertFalse(poll["voted"])
		self.vote(self.volunteer, thread, "Monday")
		self.assertEqual(self.poll_of(self.volunteer, thread)["voterCount"], 0)

	def test_single_choice_replaces_and_multiple_choice_adds(self):
		single, multiple = self.poll(), self.poll(poll_multiple=True)
		for thread in (single, multiple):
			self.vote(self.volunteer, thread, "Monday")
			self.vote(self.volunteer, thread, "Friday")
		self.assertEqual(
			self.counts(self.poll_of(self.volunteer, single)), {"Monday": 0, "Wednesday": 0, "Friday": 1}
		)
		self.assertEqual(
			self.counts(self.poll_of(self.volunteer, multiple)), {"Monday": 1, "Wednesday": 0, "Friday": 1}
		)
		self.assertEqual(self.poll_of(self.volunteer, multiple)["voterCount"], 1)

	def test_anonymous_poll_hides_voters(self):
		thread = self.poll(poll_anonymous=True)
		self.vote(self.volunteer, thread, "Monday")
		poll = self.poll_of(self.lead, thread)
		self.assertEqual(self.counts(poll)["Monday"], 1)
		self.assertTrue(all(o["voters"] == [] for o in poll["options"]))
		self.assertTrue(self.poll_of(self.volunteer, thread)["options"][0]["mine"])

	def test_live_votes_never_name_voters_of_an_anonymous_poll(self):
		for anonymous, voters in ((True, []), (False, [self.volunteer])):
			thread = self.poll(poll_anonymous=anonymous)
			self.vote(self.volunteer, thread, "Monday")
			poll = self.live_updates(thread)[self.lead]["poll"]
			self.assertEqual(poll["options"][0], {"count": 1, "voters": voters})
			self.assertNotIn("voted", poll)

	def test_only_the_audience_can_vote_on_real_options(self):
		thread, other = self.poll(), self.poll()
		option = self.poll_of(self.lead, thread)["options"][0]["id"]
		frappe.set_user(self.outsider)
		self.assertRaises(frappe.PermissionError, api.vote, thread, option)
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.ValidationError, api.vote, other, option)
		self.assertRaises(frappe.ValidationError, api.vote, self.post(self.lead, [self.block]), option)

	def test_closed_poll_refuses_votes(self):
		thread = self.poll()
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.PermissionError, api.close_poll, thread)
		frappe.set_user(self.lead)
		api.close_poll(thread)
		self.assertTrue(self.poll_of(self.volunteer, thread)["closed"])
		self.assertRaises(frappe.ValidationError, self.vote, self.volunteer, thread, "Monday")

	def test_reminder_emails_only_people_who_have_not_voted(self):
		thread = self.poll()
		self.vote(self.coordinator, thread, "Monday")
		frappe.set_user(self.volunteer)
		self.assertRaises(frappe.PermissionError, api.remind_poll, thread)
		frappe.set_user(self.lead)
		with patch.object(frappe, "sendmail", side_effect=frappe.OutgoingEmailError):
			self.assertRaises(frappe.OutgoingEmailError, api.remind_poll, thread)
		with patch.object(frappe, "sendmail") as sendmail:
			api.remind_poll(thread)
			self.assertRaises(frappe.ValidationError, api.remind_poll, thread)
		recipients = sendmail.call_args.kwargs["recipients"]
		self.assertIn(self.volunteer, recipients)
		self.assertNotIn(self.coordinator, recipients)
		self.assertNotIn(self.lead, recipients)
		self.assertNotIn(self.outsider, recipients)

	def test_reminder_for_a_poll_by_name_emails_only_those_people(self):
		frappe.set_user(self.lead)
		thread = api.create_thread("Day?", "", people=[self.volunteer], poll_options=["Monday", "Friday"])
		with patch.object(frappe, "sendmail") as sendmail:
			self.assertEqual(api.remind_poll(thread["name"]), 1)
		self.assertEqual(sendmail.call_args.kwargs["recipients"], [self.volunteer])

	def test_deleting_a_poll_removes_its_votes(self):
		thread = self.poll()
		self.vote(self.volunteer, thread, "Monday")
		frappe.set_user(self.lead)
		api.delete_message("CrecheConnect Thread", thread)
		self.assertFalse(frappe.db.exists("CrecheConnect Poll Vote", {"thread": thread}))

	def test_resource_link_must_be_a_file_or_web_link(self):
		doc = {"doctype": "CrecheConnect Resource", "title": "Guide", "kind": "Link"}
		with self.assertRaises(frappe.ValidationError):
			insert({**doc, "files": [{"url": "javascript:alert(1)"}]})

	def test_reply_can_be_only_audio_or_video_but_not_empty(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		api.add_reply(name, '<audio src="/files/a.mp3" controls=""></audio>')
		api.add_reply(name, '<video src="/files/a.mp4" controls=""></video>')
		with self.assertRaisesRegex(frappe.ValidationError, "Write a reply"):
			api.add_reply(name, "<p> </p>")

	def test_reply_media_is_private_to_the_thread_audience(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		file = insert({"doctype": "File", "file_name": "note.mp3", "content": b"voice", "is_private": 1})
		reply = api.add_reply(name, f'<audio src="{file.file_url}" controls=""></audio>')
		file.reload()
		self.assertEqual((file.attached_to_doctype, file.attached_to_name), ("CrecheConnect Thread", name))
		frappe.set_user(self.coordinator)
		self.assertTrue(file.is_downloadable())
		frappe.set_user(self.outsider)
		self.assertFalse(file.is_downloadable())
		self.assertEqual(frappe.get_list("CrecheConnect Thread"), [])
		for child in ("CrecheConnect Thread Place", "CrecheConnect Poll Option"):
			self.assertEqual(
				frappe.get_list(child, parent_doctype="CrecheConnect Thread", fields=["parent"]), []
			)
		stranger = insert(
			{
				"doctype": "User",
				"email": "media-stranger@crecheconnect.test",
				"first_name": "stranger",
				"user_type": "Website User",
			}
		).name
		frappe.set_user("Administrator")
		everyone = self.post("Administrator", [self.root])
		frappe.set_user(self.volunteer)
		public = insert({"doctype": "File", "file_name": "all.mp3", "content": b"all", "is_private": 1})
		api.add_reply(everyone, f'<audio src="{public.file_url}" controls=""></audio>')
		frappe.set_user(stranger)
		self.assertFalse(file.is_downloadable())
		self.assertFalse(public.reload().is_downloadable())
		frappe.set_user(self.coordinator)
		other = api.add_reply(name, f'<audio src="{file.file_url}" controls=""></audio>')
		frappe.set_user("Administrator")
		frappe.delete_doc("CrecheConnect Reply", other["id"])
		self.assertTrue(frappe.db.exists("File", file.name))
		frappe.delete_doc("CrecheConnect Reply", reply["id"])
		self.assertFalse(frappe.db.exists("File", file.name))

	def test_attached_documents_open_for_the_audience_only(self):
		for name in ("plan.docx", 'Stock & "kits" (1).xlsx', "पोषण सूची.xls"):
			with self.subTest(name):
				thread = self.post(self.lead, [self.state])
				frappe.set_user(self.volunteer)
				file = insert(
					{"doctype": "File", "file_name": name, "content": name.encode(), "is_private": 1}
				)
				url, label = frappe.utils.escape_html(file.file_url), frappe.utils.escape_html(name)
				reply = api.add_reply(
					thread, f'<p><a data-attachment="" src="{url}" href="{url}">{label}</a></p>'
				)
				file.reload()
				frappe.set_user(self.coordinator)
				self.assertTrue(file.is_downloadable())
				frappe.set_user(self.outsider)
				self.assertFalse(file.is_downloadable())
				frappe.set_user("Administrator")
				frappe.delete_doc("CrecheConnect Reply", reply["id"])
				self.assertFalse(frappe.db.exists("File", file.name))

	def test_deleting_a_thread_deletes_its_media(self):
		name = self.post(self.lead, [self.state])
		frappe.set_user(self.volunteer)
		file = insert({"doctype": "File", "file_name": "gone.mp4", "content": b"video", "is_private": 1})
		api.add_reply(name, f'<video src="{file.file_url}" controls=""></video>')
		frappe.set_user(self.lead)
		api.delete_message("CrecheConnect Thread", name)
		self.assertFalse(frappe.db.exists("File", file.name))

	def test_audio_uploads_are_capped_at_10_mb(self):
		big = b"0" * (10 * 1024 * 1024 + 1)
		with self.assertRaisesRegex(frappe.ValidationError, "Audio can be up to 10 MB"):
			insert({"doctype": "File", "file_name": "voice-note.mp3", "content": big})
		insert({"doctype": "File", "file_name": "voice-note.m4a", "content": b"0" * 1024})
		insert({"doctype": "File", "file_name": "clip.mp4", "content": big})

	def test_resource_audience_limits_who_sees_it_and_its_files(self):
		file = insert({"doctype": "File", "file_name": "block-plan.txt", "content": "plan", "is_private": 1})
		resource = insert(
			{
				"doctype": "CrecheConnect Resource",
				"title": "Block plan",
				"kind": "Document",
				"files": [{"url": file.file_url}],
				"places": [{"place": self.district}],
				"designations": [{"designation": "Test volunteer"}],
			}
		)
		file.reload()
		for user, sees in ((self.volunteer, True), (self.coordinator, False), (self.outsider, False)):
			frappe.set_user(user)
			self.assertEqual(resource.name in [r.name for r in api.get_boot()["resources"]], sees, user)
			self.assertEqual(file.is_downloadable(), sees, user)

	def test_resource_audience_rows_do_not_leak_into_the_feed(self):
		name = self.post(self.lead, [self.block])
		resource = insert(
			{
				"doctype": "CrecheConnect Resource",
				"title": "Elsewhere",
				"kind": "Link",
				"files": [{"url": "https://example.com"}],
				"places": [{"place": self.other_state}],
			}
		)
		frappe.db.set_value("CrecheConnect Thread Place", {"parent": resource.name}, "parent", name)
		self.assertNotIn(name, self.visible_to(self.outsider))

	def test_uploaded_resource_file_is_private_to_members(self):
		file = insert({"doctype": "File", "file_name": "guide.txt", "content": "hello", "is_private": 1})
		resource = insert(
			{
				"doctype": "CrecheConnect Resource",
				"title": "Guide",
				"kind": "Document",
				"files": [{"url": file.file_url}],
			}
		)
		file.reload()
		self.assertEqual((file.attached_to_doctype, file.attached_to_name), (resource.doctype, resource.name))
		frappe.set_user(self.volunteer)
		self.assertTrue(file.is_downloadable())
		stranger = insert(
			{
				"doctype": "User",
				"email": "stranger@crecheconnect.test",
				"first_name": "stranger",
				"user_type": "Website User",
			}
		).name
		frappe.set_user("Administrator")
		everyone = self.post("Administrator", [self.root])
		frappe.set_user(self.volunteer)
		public = insert({"doctype": "File", "file_name": "all.mp3", "content": b"all", "is_private": 1})
		api.add_reply(everyone, f'<audio src="{public.file_url}" controls=""></audio>')
		frappe.set_user(stranger)
		self.assertFalse(file.is_downloadable())
		self.assertFalse(public.reload().is_downloadable())
		self.assertEqual(frappe.get_list("CrecheConnect Resource"), [])

	def test_avatar_is_a_preset_or_your_own_upload(self):
		frappe.set_user(self.coordinator)
		theirs = insert({"doctype": "File", "file_name": "them.png", "content": b"x"}).file_url
		frappe.set_user(self.volunteer)
		mine = insert({"doctype": "File", "file_name": "me.png", "content": b"me"}).file_url
		for image in ["/assets/creche_connect/avatars/3.svg", mine, None]:
			api.set_avatar(image)
			self.assertEqual(api.get_boot()["me"].image, image)
		link = insert({"doctype": "File", "file_url": "https://example.com/me.png"}).file_url
		for image in [theirs, link, "https://example.com/x.png", "/assets/frappe/x.svg"]:
			self.assertRaises(frappe.ValidationError, api.set_avatar, image)

	def test_member_picks_their_own_language(self):
		frappe.set_user(self.volunteer)
		frappe.call(api.set_language, language="hi")
		self.assertEqual(frappe.db.get_value("User", self.volunteer, "language"), "hi")
		self.assertIsNone(frappe.db.get_value("User", self.coordinator, "language"))
		self.assertEqual([lang.name for lang in api.get_boot()["languages"]], ["en", "hi"])
		self.assertRaises(frappe.ValidationError, api.set_language, "fr")
		insert({"doctype": "Translation", "language": "fr", "source_text": "Feed", "translated_text": "Fil"})
		api.set_language("fr")
		self.assertEqual(frappe.db.get_value("User", self.volunteer, "language"), "fr")
