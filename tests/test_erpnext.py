"""How the app plugs into ERPNext, against the stand-in Frappe in fake_frappe/."""

import typing

import frappe
import pytest
from frappe.core.doctype.sms_settings import sms_settings as frappe_sms

from smsjambo import client as client_module
from smsjambo import sms


class Row:
	def __init__(self, **kw):
		self.__dict__.update(kw)


class Doc:
	def __init__(self, **kw):
		self.__dict__.update(kw)
		self.flags = Row()
		self.saved = 0

	def get(self, key, default=None):
		return getattr(self, key, default)

	def set(self, key, value):
		setattr(self, key, value)

	def append(self, key, row):
		getattr(self, key).append(Row(**row))

	def get_password(self, field, raise_exception=True):
		return getattr(self, "_" + field, "")

	def save(self):
		self.saved += 1


class FakeClient:
	sent: typing.ClassVar[list] = []
	reply: typing.ClassVar[dict] = {}
	error = None

	def __init__(self, key, base):
		self.key, self.base = key, base

	def send(self, numbers, message):
		if FakeClient.error:
			raise client_module.SmsJamboError(FakeClient.error)
		FakeClient.sent.append((numbers, message))
		return FakeClient.reply


@pytest.fixture(autouse=True)
def site(monkeypatch):
	frappe.reset()
	frappe_sms.sent_via_gateway.clear()
	monkeypatch.setattr(frappe_sms, "_send_sms", frappe_sms._send_sms_15)
	monkeypatch.setattr(sms, "SmsJamboClient", FakeClient)
	FakeClient.sent, FakeClient.reply, FakeClient.error = (
		[],
		{"status": "submitted", "reference": "r1", "success_count": 2, "failed_count": 0},
		None,
	)
	frappe.docs["SmsJambo Settings"] = Doc(
		enabled=1,
		route_erpnext_sms=1,
		keep_log=1,
		api_base_url="https://wave.smsjambo.com/api/v1",
		_api_key="key123",
	)
	frappe.docs["SMS Settings"] = Doc(
		sms_gateway_url="",
		message_parameter="",
		receiver_parameter="",
		use_post=0,
		parameters=[],
		allowed_roles=[],
	)
	yield


def frappe16(monkeypatch):
	monkeypatch.setattr(frappe_sms, "_send_sms", frappe_sms._send_sms_16)


# ── Which Frappe ────────────────────────────────────────────────────────────


def test_frappe_15_has_no_hook_and_16_does(monkeypatch):
	assert sms.hook_supported() is False
	frappe16(monkeypatch)
	assert sms.hook_supported() is True


# ── Frappe 16: the hook ─────────────────────────────────────────────────────


def test_hook_sends_all_numbers_in_one_request_and_logs_it():
	result = sms.send_sms('["0772 123456", "0701234567"]', b"Invoice ready")
	assert FakeClient.sent == [(["0772123456", "0701234567"], "Invoice ready")]
	assert result["ok"] and result["reference"] == "r1"
	assert frappe.messages == [f"SMS sent to {2} number(s) through SmsJambo."]
	log = frappe.logs[0]
	assert (
		log["status"] == "Sent"
		and log["source"] == "ERPNext"
		and log["recipient_count"] == 2
		and log["reference"] == "r1"
	)


def test_hook_hands_back_to_frappe_when_switched_off():
	frappe.docs["SmsJambo Settings"].route_erpnext_sms = 0
	frappe.docs["SMS Settings"].sms_gateway_url = "https://other-gateway.example/send"
	assert sms.send_sms(["0772123456"], "Hi") == "gateway"
	assert FakeClient.sent == [] and len(frappe_sms.sent_via_gateway) == 1


def test_hook_error_stops_with_smsjambo_message_and_is_logged():
	FakeClient.error = "Insufficient balance."
	with pytest.raises(frappe.ValidationError, match=r"Insufficient balance\."):
		sms.send_sms(["0772123456"], "Hi")
	assert frappe.logs[0]["status"] == "Failed" and frappe.logs[0]["error"] == "Insufficient balance."


@pytest.mark.parametrize(
	"reply, status",
	[
		({"status": "submitted", "success_count": 1, "failed_count": 1}, "Partly sent"),
		({"status": "queued", "queued_count": 1200, "skipped_count": 3}, "Queued"),
		(
			{
				"status": "submitted",
				"success_count": 0,
				"failed_count": 0,
				"international_blocked": 1,
				"message": "International numbers are blocked",
			},
			"Failed",
		),
	],
)
def test_log_status(reply, status):
	FakeClient.reply = reply
	sms.send(["0772123456"], "Hi", raise_on_error=False)
	assert frappe.logs[0]["status"] == status


def test_no_log_when_turned_off():
	frappe.docs["SmsJambo Settings"].keep_log = 0
	sms.send(["0772123456"], "Hi")
	assert frappe.logs == []


def test_sending_needs_smsjambo_enabled():
	frappe.docs["SmsJambo Settings"].enabled = 0
	with pytest.raises(frappe.ValidationError):
		sms.send(["0772123456"], "Hi")


# ── Frappe 14/15: SMS Settings ───────────────────────────────────────────────


def test_frappe_15_fills_in_sms_settings():
	assert sms.sync_sms_settings(frappe.docs["SmsJambo Settings"]) is True
	s = frappe.docs["SMS Settings"]
	assert s.sms_gateway_url == "https://wave.smsjambo.com/api/v1/sms"
	assert (s.message_parameter, s.receiver_parameter, s.use_post) == ("message", "recipients", 1)
	assert [(p.parameter, p.value, p.header) for p in s.parameters] == [
		("Authorization", "Bearer key123", 1),
		("Content-Type", "application/json", 1),
	]
	assert s.saved == 1 and s.flags.ignore_mandatory


def test_frappe_15_switching_off_clears_only_smsjambo():
	settings = frappe.docs["SmsJambo Settings"]
	sms.sync_sms_settings(settings)
	settings.enabled = 0
	assert sms.sync_sms_settings(settings) is True
	s = frappe.docs["SMS Settings"]
	assert s.sms_gateway_url == "" and s.parameters == []


def test_another_gateway_is_left_alone():
	s = frappe.docs["SMS Settings"]
	s.sms_gateway_url = "https://other-gateway.example/send"
	s.parameters = [Row(parameter="Authorization", value="x", header=1)]
	settings = frappe.docs["SmsJambo Settings"]
	settings.enabled = 0
	assert sms.sync_sms_settings(settings) is False
	assert s.sms_gateway_url == "https://other-gateway.example/send" and s.saved == 0


def test_a_changed_address_replaces_the_old_one():
	settings = frappe.docs["SmsJambo Settings"]
	sms.sync_sms_settings(settings)
	settings.api_base_url = "https://partner.example.com/api/v1"
	settings.enabled = 0
	assert sms.sync_sms_settings(settings, previous_base_url="https://wave.smsjambo.com/api/v1") is True
	assert frappe.docs["SMS Settings"].sms_gateway_url == ""


def test_frappe_16_never_copies_the_key_into_sms_settings(monkeypatch):
	frappe16(monkeypatch)
	assert sms.sync_sms_settings(frappe.docs["SmsJambo Settings"]) is False
	assert frappe.docs["SMS Settings"].parameters == []


def test_uninstall_takes_smsjambo_out_of_sms_settings():
	sms.sync_sms_settings(frappe.docs["SmsJambo Settings"])
	sms.before_uninstall()
	assert frappe.docs["SMS Settings"].sms_gateway_url == ""


# ── Browser methods ──────────────────────────────────────────────────────────


def test_send_sms_method_checks_roles():
	from smsjambo import api

	frappe.roles[:] = ["Sales User"]
	with pytest.raises(frappe.PermissionError):
		api.send_sms('["0772123456"]', "Hi")
	frappe.docs["SMS Settings"].allowed_roles = [Row(role="Sales User")]
	assert api.send_sms('["0772123456"]', "Hi")["ok"]
	assert FakeClient.sent[0][0] == ["0772123456"]


def test_check_connection_saves_the_balance_on_the_settings(monkeypatch):
	from smsjambo import api

	class BalanceClient(FakeClient):
		def balance(self):
			return {"balance": 245300.0, "currency": "UGX", "account_id": 1}

	monkeypatch.setattr(api, "get_client", lambda settings: BalanceClient("k", "u"))
	assert api.check_connection() == {"balance": "UGX 245,300"}
	settings = frappe.docs["SmsJambo Settings"]
	assert settings.balance == "UGX 245,300" and settings.last_checked is not None
