"""The API client on its own: requests, replies and errors (no network)."""

import pytest
import requests

from smsjambo.client import SmsJamboClient, SmsJamboError, clean_base_url, clean_numbers


class Reply:
	def __init__(self, status, body):
		self.status_code = status
		self._body = body

	def json(self):
		if isinstance(self._body, Exception):
			raise self._body
		return self._body


class Session:
	"""Answers with the replies given, in order, and records each request."""

	def __init__(self, *replies):
		self.replies = list(replies)
		self.calls = []

	def request(self, method, url, json=None, headers=None, timeout=None):
		self.calls.append(
			{"method": method, "url": url, "json": json, "headers": headers, "timeout": timeout}
		)
		reply = self.replies.pop(0)
		if isinstance(reply, Exception):
			raise reply
		return reply


def client(*replies):
	session = Session(*replies)
	return SmsJamboClient(" key123 ", session=session), session


def test_base_url_is_tidied():
	assert clean_base_url(None) == "https://wave.smsjambo.com/api/v1"
	assert clean_base_url("https://wave.smsjambo.com/api/v1/") == "https://wave.smsjambo.com/api/v1"
	assert clean_base_url("https://wave.smsjambo.com/api/v1/sms") == "https://wave.smsjambo.com/api/v1"
	assert clean_base_url("partner.smsjambo.com/api/v1") == "https://partner.smsjambo.com/api/v1"


def test_numbers_are_split_cleaned_and_unique():
	assert clean_numbers("0772 123 456, +256-701-234-567\n0772123456;") == ["0772123456", "+256701234567"]
	assert clean_numbers(["(0772) 123456", None, "", "0772123456"]) == ["0772123456"]
	assert clean_numbers(None) == []


def test_send_posts_json_with_the_key_and_a_retry_key():
	c, s = client(
		Reply(200, {"ok": True, "data": {"status": "submitted", "reference": "abc", "success_count": 2}})
	)
	data = c.send("0772 123456, 0701234567", " Hello ")
	assert data["reference"] == "abc"
	call = s.calls[0]
	assert call["method"] == "POST"
	assert call["url"] == "https://wave.smsjambo.com/api/v1/sms"
	assert call["json"] == {"message": "Hello", "recipients": ["0772123456", "0701234567"]}
	assert call["headers"]["Authorization"] == "Bearer key123"
	assert call["headers"]["Idempotency-Key"].startswith("erpnext-")
	assert call["timeout"] == 30


def test_a_dropped_connection_is_retried_once_with_the_same_key():
	c, s = client(
		requests.ConnectionError("reset"), Reply(200, {"ok": True, "data": {"status": "submitted"}})
	)
	c.send(["0772123456"], "Hi")
	assert len(s.calls) == 2
	assert s.calls[0]["headers"]["Idempotency-Key"] == s.calls[1]["headers"]["Idempotency-Key"]


def test_no_connection_twice_gives_a_plain_message():
	c, _ = client(requests.Timeout(), requests.Timeout())
	with pytest.raises(SmsJamboError) as e:
		c.send(["0772123456"], "Hi")
	assert e.value.code == "network"
	assert "Could not reach SmsJambo" in e.value.message


def test_balance_is_not_retried_and_parsed():
	c, s = client(
		Reply(200, {"ok": True, "data": {"account_id": 7, "balance": "12500.50", "currency": "UGX"}})
	)
	assert c.balance() == {"balance": 12500.5, "currency": "UGX", "account_id": 7}
	assert s.calls[0]["method"] == "GET" and s.calls[0]["url"].endswith("/balance")


@pytest.mark.parametrize(
	"status, body, expected",
	[
		(
			401,
			{"ok": False, "error": {"code": "unauthorized", "message": "A valid API key is required."}},
			"did not accept the API key",
		),
		(
			402,
			{"ok": False, "error": {"code": "send_failed", "message": "Insufficient balance."}},
			"Insufficient balance.",
		),
		(
			422,
			{
				"ok": False,
				"error": {"code": "validation_error", "message": "message and recipients are required."},
			},
			"message and recipients",
		),
		(429, {"ok": False, "error": {"code": "rate_limited", "message": "x"}}, "Too many requests"),
		(500, ValueError("not json"), "Unexpected reply from SmsJambo (HTTP 500)"),
		(200, ["not", "an", "object"], "Unexpected reply"),
	],
)
def test_errors_come_back_readable(status, body, expected):
	c, _ = client(Reply(status, body))
	with pytest.raises(SmsJamboError) as e:
		c.send(["0772123456"], "Hi")
	assert expected in e.value.message
	assert e.value.status == status


def test_nothing_is_sent_without_a_key_numbers_or_text():
	with pytest.raises(SmsJamboError):
		SmsJamboClient("")
	c, s = client()
	with pytest.raises(SmsJamboError):
		c.send([], "Hi")
	with pytest.raises(SmsJamboError):
		c.send(["0772123456"], "   ")
	assert s.calls == []
