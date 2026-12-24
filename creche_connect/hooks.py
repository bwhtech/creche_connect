app_name = "creche_connect"
app_title = "CrecheConnect"
app_publisher = "BWH"
app_description = "Audience-targeted threads for field programmes"
app_email = "vishwajeet@bwh.tech"
app_license = "mit"

use_json_request_body = True
export_python_type_annotations = True
require_type_annotated_api_methods = True

app_logo_url = "/assets/creche_connect/logo.png"
website_context = {
	"favicon": "/assets/creche_connect/logo.png",
	"splash_image": "/assets/creche_connect/logo.png",
}

add_to_apps_screen = [
	{
		"name": "creche_connect",
		"logo": "/assets/creche_connect/logo.png",
		"title": "CrecheConnect",
		"route": "/c",
	}
]

website_route_rules = [{"from_route": "/c/<path:app_path>", "to_route": "c"}]
page_renderer = ["creche_connect.service_worker.ServiceWorker"]
has_permission = {
	"CrecheConnect Resource": "creche_connect.crecheconnect.doctype.crecheconnect_resource.crecheconnect_resource.has_permission",
	"CrecheConnect Thread": "creche_connect.crecheconnect.doctype.crecheconnect_thread.crecheconnect_thread.has_permission",
}
permission_query_conditions = {
	"CrecheConnect Resource": "creche_connect.api.admin_only_conditions",
	"CrecheConnect Thread": "creche_connect.api.admin_only_conditions",
}
website_redirects = [{"source": "/", "target": "/c"}]

sqlite_search = ["creche_connect.search.CrecheConnectSearch"]

_BOOT_CACHE_EVENTS = {
	"after_insert": "creche_connect.api.clear_boot_cache",
	"on_update": "creche_connect.api.clear_boot_cache",
	"on_trash": "creche_connect.api.clear_boot_cache",
}
doc_events = {
	"File": {"before_insert": "creche_connect.files.check_audio_size"},
	"CrecheConnect Member": _BOOT_CACHE_EVENTS,
	"CrecheConnect Place": _BOOT_CACHE_EVENTS,
	"CrecheConnect Designation": _BOOT_CACHE_EVENTS,
	"CrecheConnect Tag": _BOOT_CACHE_EVENTS,
	"CrecheConnect Resource": _BOOT_CACHE_EVENTS,
	"User": _BOOT_CACHE_EVENTS,
	"Translation": _BOOT_CACHE_EVENTS,
}
after_migrate = ["creche_connect.push.ensure_vapid_key"]
