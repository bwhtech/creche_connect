import frappe

from creche_connect.crecheconnect.doctype.crecheconnect_resource.crecheconnect_resource import attach_files


def execute():
	for name in frappe.get_all("CrecheConnect Resource", pluck="name"):
		resource = frappe.get_doc("CrecheConnect Resource", name)
		attach_files(resource, [resource.owner, resource.modified_by])
