"""Frappe's SMS gateway, reduced to what the app calls. Tests set
_send_sms = _send_sms_16 to stand in for Frappe 16 (which calls the send_sms hook)."""

sent_via_gateway: list = []


def _send_sms_15(receiver_list, msg, sender_name="", success_msg=True):
	return send_via_gateway({})


def _send_sms_16(receiver_list, msg, sender_name="", success_msg=True):
	send_sms_hook_methods = frappe.get_hooks("send_sms")  # noqa: F821
	return send_sms_hook_methods


_send_sms = _send_sms_15


def validate_receiver_nos(receiver_list):
	return [d.replace(" ", "") for d in receiver_list if d]


def send_via_gateway(arg):
	sent_via_gateway.append(arg)
	return "gateway"
