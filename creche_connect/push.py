import json
from urllib.parse import urlparse

import frappe
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from frappe import _
from frappe.desk.notifications import extract_mentions
from frappe.utils import get_fullname, get_url, strip_html
from frappe.utils.password import get_decrypted_password, set_encrypted_password
from py_vapid import Vapid
from py_vapid.utils import b64urlencode
from pywebpush import WebPushException, webpush

from creche_connect.api import GROUP_MENTION, doc_audience, load_threads, thread_audience, thread_url

SUBSCRIPTION = "CrecheConnect Push Subscription"
VAPID_KEY = (SUBSCRIPTION, "vapid", "private_key")
PUSH_HOSTS = ("fcm.googleapis.com", "push.apple.com", "push.services.mozilla.com", "notify.windows.com")


def ensure_vapid_key():
	if not get_decrypted_password(*VAPID_KEY, raise_exception=False):
		key = Vapid()
		key.generate_keys()
		raw = b64urlencode(key.private_key.private_numbers().private_value.to_bytes(32))
		set_encrypted_password(SUBSCRIPTION, "vapid", raw, "private_key")


def vapid() -> Vapid:
	return Vapid.from_raw(get_decrypted_password(*VAPID_KEY).encode())


@frappe.whitelist(methods=["GET"])
def get_public_key() -> str:
	return b64urlencode(vapid().public_key.public_bytes(Encoding.X962, PublicFormat.UncompressedPoint))


@frappe.whitelist(methods=["POST"])
def subscribe(subscription: dict):
	endpoint = subscription.get("endpoint") or ""
	url = urlparse(endpoint)
	host = (url.hostname or "").rstrip(".").lower()
	odd = url.port or url.username or "\\" in endpoint
	if odd or url.scheme != "https" or not any(host == h or host.endswith(f".{h}") for h in PUSH_HOSTS):
		frappe.throw(_("This device can't receive notifications"))
	if frappe.db.exists(SUBSCRIPTION, {"user": frappe.session.user, "endpoint": endpoint}):
		return
	frappe.db.delete(SUBSCRIPTION, {"endpoint": endpoint})
	frappe.get_doc(
		{
			"doctype": SUBSCRIPTION,
			"user": frappe.session.user,
			"endpoint": endpoint,
			"subscription": subscription,
		}
	).insert(ignore_permissions=True)


@frappe.whitelist(methods=["POST"])
def unsubscribe(endpoint: str):
	frappe.db.delete(SUBSCRIPTION, {"endpoint": endpoint, "user": frappe.session.user})


def push(bodies: dict, title: str, url: str):
	users = frappe.get_all("User", {"name": ["in", list(bodies)], "enabled": 1}, pluck="name")
	subscriptions = frappe.get_all(
		SUBSCRIPTION, filters={"user": ["in", users]}, fields=["name", "user", "subscription"]
	)
	if not subscriptions:
		return
	key, site = vapid(), get_url()
	contact = site if site.startswith("https://") else "mailto:noreply@example.com"
	for s in subscriptions:
		try:
			webpush(
				json.loads(s.subscription),
				json.dumps({"title": title, "body": bodies[s.user], "url": url}),
				vapid_private_key=key,
				vapid_claims={"sub": contact},
				ttl=86400,
				timeout=10,
			)
		except WebPushException as e:
			if e.response is not None and e.response.status_code in (404, 410):
				frappe.db.delete(SUBSCRIPTION, s.name)
			else:
				frappe.log_error("CrecheConnect push failed")
		except Exception:
			frappe.log_error("CrecheConnect push failed")


def preview(html: str | None) -> str:
	return strip_html(html or "").strip()[:200] or _("Sent a picture, audio or video")


def queue(job: str, name):
	if frappe.db.count(SUBSCRIPTION):
		frappe.enqueue(f"creche_connect.push.{job}", enqueue_after_commit=True, name=str(name))


def notify_settings(thread: str) -> dict:
	return dict(
		frappe.get_all(
			"CrecheConnect Thread Visit",
			filters={"thread": thread, "notify": ["is", "set"]},
			fields=["user", "notify"],
			as_list=True,
		)
	)


def with_setting(settings: dict, value: str) -> set:
	return {u for u, n in settings.items() if n == value}


def mentioned_users(ids: set, audience: set) -> set:
	designations = [i.removeprefix(GROUP_MENTION) for i in ids if i.startswith(GROUP_MENTION)]
	if designations:
		ids |= set(
			frappe.get_all("CrecheConnect Member", {"designation": ["in", designations]}, pluck="user")
		)
	return ids & audience


def thread_created(name: str):
	thread = frappe.get_doc("CrecheConnect Thread", name)
	body = f"{get_fullname(thread.owner)}: {preview(thread.content)}"
	push(dict.fromkeys(thread_audience(name) - {thread.owner}, body), thread.title, thread_url(name))


def reshare_created(name: str):
	thread_name, user = frappe.db.get_value("CrecheConnect Reshare", name, ["thread", "user"])
	thread = load_threads({"name": thread_name})[0]
	reshare = thread.reshares[user]
	body = _("{0} reshared: {1}").format(get_fullname(user), reshare.note or preview(thread.content))
	muted = with_setting(notify_settings(thread.name), "Mute")
	push(
		dict.fromkeys(doc_audience(reshare) - {user, thread.owner} - muted, body),
		thread.title,
		thread_url(thread.name),
	)


def reply_created(name: str):
	reply = frappe.get_doc("CrecheConnect Reply", name)
	thread = frappe.get_doc("CrecheConnect Thread", reply.thread)
	author, text = get_fullname(reply.owner), preview(reply.content)
	settings = notify_settings(thread.name)
	followers = with_setting(settings, "Follow")
	mention_ids = set(extract_mentions(reply.content or ""))
	audience = thread_audience(thread.name) | {thread.owner} if followers or mention_ids else {thread.owner}
	mentioned = mentioned_users(mention_ids, audience)
	bodies = dict.fromkeys(
		({thread.owner} | followers) & audience - with_setting(settings, "Mute"), f"{author}: {text}"
	)
	bodies |= dict.fromkeys(mentioned, _("{0} mentioned you: {1}").format(author, text))
	bodies.pop(reply.owner, None)
	push(bodies, thread.title, f"{thread_url(thread.name)}?reply={name}")
