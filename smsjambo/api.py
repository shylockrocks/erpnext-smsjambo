"""Methods the SmsJambo Settings page and other apps call from the browser."""

import frappe
from frappe import _
from frappe.utils import now_datetime

from smsjambo.client import SmsJamboError
from smsjambo.sms import SETTINGS, get_client, send


@frappe.whitelist(methods=["POST"])
def check_connection():
	"""Ask SmsJambo for the balance with the saved key, and show it on the page."""
	frappe.only_for("System Manager")
	settings = frappe.get_doc(SETTINGS)
	try:
		balance = get_client(settings).balance()
	except SmsJamboError as e:
		frappe.throw(e.message, title=_("Could not connect"))
	text = "{} {:,.0f}".format(balance["currency"], balance["balance"])
	frappe.db.set_value(SETTINGS, SETTINGS, {"balance": text, "last_checked": now_datetime()})
	return {"balance": text}


@frappe.whitelist(methods=["POST"])
def send_test_sms(number: str):
	"""Send one real test message (charged like any other SMS)."""
	frappe.only_for("System Manager")
	return send(
		[number],
		_("Test message from {0} through SmsJambo. Your SMS setup works.").format(
			frappe.db.get_single_value("System Settings", "app_name") or "ERPNext"
		),
		source="Test",
	)


@frappe.whitelist(methods=["POST"])
def send_sms(recipients, message: str):
	"""Send an SMS from client code: frappe.call("smsjambo.api.send_sms", {recipients, message}).
	Allowed for System Managers and the roles listed in SMS Settings."""
	_check_sms_permission()
	if isinstance(recipients, str) and recipients.strip().startswith("["):
		recipients = frappe.parse_json(recipients)
	return send(recipients, message, source="API")


def _check_sms_permission():
	"""Frappe's own rule (System Manager, or a role allowed in SMS Settings)."""
	roles = set(frappe.get_roles())
	if "System Manager" in roles:
		return
	allowed = {d.role for d in frappe.get_single("SMS Settings").get("allowed_roles") or [] if d.role}
	if not roles & allowed:
		frappe.throw(_("You are not permitted to send SMS"), frappe.PermissionError)
