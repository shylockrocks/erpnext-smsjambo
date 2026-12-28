"""A small client for the SmsJambo SMS API (https://wave.smsjambo.com/developers).

Plain Python with no Frappe imports, so it can be tested on its own and reused
from any script. The API takes a key as a Bearer token and answers with JSON:
{"ok": true, "data": {...}} or {"ok": false, "error": {"code": ..., "message": ...}}.
"""

import re
import uuid

import requests

DEFAULT_BASE_URL = "https://wave.smsjambo.com/api/v1"
USER_AGENT = "erpnext-smsjambo/1.0"
TIMEOUT = 30

_FRIENDLY = {
	401: "SmsJambo did not accept the API key. Copy it again from SmsJambo → Developers.",
	403: "Your SmsJambo account is suspended. Contact SmsJambo support.",
	429: "Too many requests to SmsJambo in a minute. Try again shortly.",
}


class SmsJamboError(Exception):
	"""The API refused a request, or could not be reached."""

	def __init__(self, message: str, code: str = "", status: int | None = None):
		super().__init__(message)
		self.message = message
		self.code = code
		self.status = status


def clean_base_url(url: str | None) -> str:
	""" "https://wave.smsjambo.com/api/v1" from what a person may paste (a trailing
	slash, or the full /sms address from the developer page)."""
	url = (url or "").strip().rstrip("/") or DEFAULT_BASE_URL
	url = re.sub(r"/(sms|balance)$", "", url)
	if not re.match(r"^https?://", url):
		url = "https://" + url
	return url


def clean_numbers(recipients) -> list[str]:
	"""Phone numbers as a list, one per number, without spaces, dashes or brackets,
	and without repeats. SmsJambo itself reads local forms such as 0772 123 456."""
	if recipients is None:
		return []
	if isinstance(recipients, str):
		recipients = re.split(r"[,;\n\r]+", recipients)
	out: list[str] = []
	for raw in recipients:
		number = re.sub(r"[\s\-().]", "", str(raw or ""))
		if number and number not in out:
			out.append(number)
	return out


class SmsJamboClient:
	def __init__(self, api_key: str, base_url: str | None = None, timeout: int = TIMEOUT, session=None):
		if not api_key:
			raise SmsJamboError("Add your SmsJambo API key first.", "no_key")
		self.api_key = api_key.strip()
		self.base_url = clean_base_url(base_url)
		self.timeout = timeout
		self.session = session or requests.Session()

	def balance(self) -> dict:
		"""{"balance": 12500.0, "currency": "UGX", "account_id": 42}"""
		data = self._request("GET", "/balance")
		return {
			"balance": float(data.get("balance") or 0),
			"currency": data.get("currency") or "UGX",
			"account_id": data.get("account_id"),
		}

	def send(self, recipients, message: str, idempotency_key: str | None = None) -> dict:
		"""Send one message to one or more numbers. Returns the API's data:
		status ("submitted" or "queued"), reference, success_count, failed_count, …"""
		numbers = clean_numbers(recipients)
		message = (message or "").strip()
		if not numbers:
			raise SmsJamboError("Add at least one phone number.", "validation_error")
		if not message:
			raise SmsJamboError("The message is empty.", "validation_error")
		# The same key on a retry means SmsJambo sends (and charges) only once.
		key = idempotency_key or "erpnext-" + uuid.uuid4().hex
		return self._request(
			"POST",
			"/sms",
			json={"message": message, "recipients": numbers},
			headers={"Idempotency-Key": key},
			retry=True,
		)

	def _request(self, method: str, path: str, json=None, headers=None, retry: bool = False) -> dict:
		all_headers = {
			"Authorization": "Bearer " + self.api_key,
			"Accept": "application/json",
			"User-Agent": USER_AGENT,
		}
		all_headers.update(headers or {})
		attempts = 2 if retry else 1
		for attempt in range(attempts):
			try:
				response = self.session.request(
					method, self.base_url + path, json=json, headers=all_headers, timeout=self.timeout
				)
				break
			except (requests.ConnectionError, requests.Timeout) as e:
				if attempt + 1 < attempts:
					continue
				raise SmsJamboError(
					"Could not reach SmsJambo. Check the internet connection and try again.", "network"
				) from e

		try:
			body = response.json()
		except ValueError:
			body = None
		if not isinstance(body, dict):
			raise SmsJamboError(
				_FRIENDLY.get(response.status_code)
				or f"Unexpected reply from SmsJambo (HTTP {response.status_code}). Check the API address.",
				"bad_reply",
				response.status_code,
			)
		if body.get("ok") is True and response.status_code < 400:
			return body.get("data") or {}

		error = body.get("error") if isinstance(body.get("error"), dict) else {}
		message = (
			_FRIENDLY.get(response.status_code) or error.get("message") or "SmsJambo refused the request."
		)
		raise SmsJamboError(message, error.get("code") or "", response.status_code)
