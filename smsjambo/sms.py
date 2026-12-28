"""Sending SMS from ERPNext through SmsJambo.

How ERPNext's own SMS (Notifications with the SMS channel, SMS Center, the
"Send SMS" buttons) reaches SmsJambo depends on the Frappe version:

* Frappe 16 and later call apps' ``send_sms`` hook (see hooks.py), so every
  message goes through ``send_sms`` below: one request for all numbers, a log
  entry, and SmsJambo's own error messages.
* Frappe 14 and 15 have no such hook. There the app fills in the standard
  SMS Settings to use SmsJambo's API (Frappe's supported way to add a gateway),
  and Frappe sends each number itself.
"""

import inspect
import json

import frappe
from frappe import _
from frappe.utils import now_datetime

from smsjambo.client import SmsJamboClient, SmsJamboError, clean_base_url, clean_numbers

SETTINGS = "SmsJambo Settings"


def get_settings():
	return frappe.get_cached_doc(SETTINGS)


def get_client(settings=None) -> SmsJamboClient:
	settings = settings or get_settings()
	return SmsJamboClient(
		settings.get_password("api_key", raise_exception=False) or "",
		settings.api_base_url,
	)


def is_active(settings=None) -> bool:
	settings = settings or get_settings()
	return bool(settings.enabled and settings.route_erpnext_sms)


def hook_supported() -> bool:
	"""Whether this Frappe calls the ``send_sms`` hook (Frappe 16 and later)."""
	from frappe.core.doctype.sms_settings import sms_settings

	try:
		return 'get_hooks("send_sms")' in inspect.getsource(sms_settings._send_sms)
	except (OSError, TypeError, AttributeError):
		return int(frappe.__version__.split(".")[0]) >= 16


def send(recipients, message: str, source: str = "API", raise_on_error: bool = True) -> dict:
	"""Send an SMS through SmsJambo and keep a log entry. For other apps and
	server-side code: ``from smsjambo.sms import send``."""
	settings = get_settings()
	numbers = clean_numbers(recipients)
	if not settings.enabled:
		frappe.throw(_("SmsJambo is not enabled. Open SmsJambo Settings to set it up."))
	try:
		result = get_client(settings).send(numbers, message)
	except SmsJamboError as e:
		log(settings, numbers, message, source, error=e.message)
		if raise_on_error:
			frappe.throw(e.message, title=_("SMS not sent"))
		return {"ok": False, "error": e.message}
	log(settings, numbers, message, source, result=result)
	return {"ok": True, **result}


def log(settings, numbers: list[str], message: str, source: str, result: dict | None = None, error: str = ""):
	if not settings.keep_log:
		return
	result = result or {}
	sent = int(result.get("success_count") or result.get("queued_count") or 0)
	failed = int(result.get("failed_count") or 0) + int(result.get("skipped_count") or 0)
	if error:
		status = "Failed"
	elif result.get("status") == "queued":
		status = "Queued"
	elif sent and not failed:
		status = "Sent"
	elif sent:
		status = "Partly sent"
	else:
		status = "Failed"
		error = error or str(result.get("message") or "")
	try:
		frappe.get_doc(
			{
				"doctype": "SmsJambo Log",
				"status": status,
				"source": source,
				"sent_on": now_datetime(),
				"sent_by": frappe.session.user,
				"recipients": "\n".join(numbers),
				"recipient_count": len(numbers),
				"success_count": sent,
				"failed_count": failed,
				"message": message,
				"reference": result.get("reference") or "",
				"error": (error or "")[:500],
			}
		).insert(ignore_permissions=True)
	except Exception:
		# A log entry must never stop a message that has already been sent.
		frappe.log_error(title="SmsJambo log entry not saved")


# ── Frappe 16+: the send_sms hook ───────────────────────────────────────────


def send_sms(receiver_list, msg, sender_name="", success_msg=True):
	"""Called by Frappe for every SMS it sends (Notifications, SMS Center, …)."""
	if isinstance(receiver_list, str):
		try:
			receiver_list = json.loads(receiver_list)
		except ValueError:
			receiver_list = [receiver_list]
		if not isinstance(receiver_list, list):
			receiver_list = [receiver_list]
	message = frappe.safe_decode(msg)

	if not is_active():
		return _frappe_gateway(receiver_list, message, success_msg)

	result = send(receiver_list, message, source="ERPNext")
	if success_msg:
		count = int(result.get("success_count") or result.get("queued_count") or 0)
		frappe.msgprint(_("SMS sent to {0} number(s) through SmsJambo.").format(count))
	return result


def _frappe_gateway(receiver_list, message, success_msg):
	"""What Frappe does without this app, for sites that installed it but did
	not switch it on for ERPNext's SMS."""
	from frappe.core.doctype.sms_settings.sms_settings import send_via_gateway, validate_receiver_nos

	arg = {
		"receiver_list": validate_receiver_nos(receiver_list),
		"message": message.encode("utf-8"),
		"success_msg": success_msg,
	}
	if frappe.db.get_single_value("SMS Settings", "sms_gateway_url"):
		return send_via_gateway(arg)
	frappe.msgprint(_("Please Update SMS Settings"))


# ── Frappe 14/15: SMS Settings pointed at SmsJambo ───────────────────────────


def _points_at_smsjambo(sms_settings, urls: set[str]) -> bool:
	url = (sms_settings.sms_gateway_url or "").strip().rstrip("/")
	return url in urls and any(p.parameter == "Authorization" for p in sms_settings.get("parameters") or [])


def sync_sms_settings(settings, previous_base_url: str | None = None):
	"""Point the standard SMS Settings at SmsJambo, or take SmsJambo out of them.

	On Frappe 16+ the hook does the work, so SmsJambo's key is never copied there."""
	ours = {clean_base_url(settings.api_base_url) + "/sms"}
	if previous_base_url:
		ours.add(clean_base_url(previous_base_url) + "/sms")

	sms = frappe.get_doc("SMS Settings")
	use_gateway = is_active(settings) and not hook_supported()

	if use_gateway:
		key = settings.get_password("api_key", raise_exception=False) or ""
		sms.sms_gateway_url = clean_base_url(settings.api_base_url) + "/sms"
		sms.message_parameter = "message"
		sms.receiver_parameter = "recipients"
		sms.use_post = 1
		sms.set("parameters", [])
		sms.append("parameters", {"parameter": "Authorization", "value": "Bearer " + key, "header": 1})
		sms.append("parameters", {"parameter": "Content-Type", "value": "application/json", "header": 1})
	elif _points_at_smsjambo(sms, ours):
		sms.sms_gateway_url = ""
		sms.message_parameter = ""
		sms.receiver_parameter = ""
		sms.use_post = 0
		sms.set("parameters", [])
	else:
		return False

	sms.flags.ignore_mandatory = True
	sms.flags.ignore_permissions = True
	sms.save()
	return True


def before_uninstall():
	"""Leave SMS Settings as they were before SmsJambo."""
	try:
		settings = frappe.get_doc(SETTINGS)
		settings.enabled = 0
		sync_sms_settings(settings)
	except Exception:
		frappe.log_error(title="SmsJambo: SMS Settings not reset on uninstall")
