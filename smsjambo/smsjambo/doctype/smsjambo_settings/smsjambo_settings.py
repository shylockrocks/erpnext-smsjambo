# Copyright (c) 2026, SmsJambo and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from smsjambo.client import clean_base_url


class SmsJamboSettings(Document):
	def validate(self):
		self.api_base_url = clean_base_url(self.api_base_url)
		if not self.api_base_url.startswith("https://"):
			frappe.throw(_("Use an https:// address, so your API key is never sent in the clear."))
		if self.enabled and not self.get_password("api_key", raise_exception=False):
			frappe.throw(_("Add your SmsJambo API key to enable SmsJambo."))
		if self.has_value_changed("api_key") or self.has_value_changed("api_base_url"):
			self.balance = ""
			self.last_checked = None

	def on_update(self):
		from smsjambo.sms import hook_supported, sync_sms_settings

		before = self.get_doc_before_save()
		changed = sync_sms_settings(self, before.api_base_url if before else None)
		if changed and self.enabled and self.route_erpnext_sms and not hook_supported():
			frappe.msgprint(
				_("SMS Settings now send through SmsJambo, so Notifications and SMS Center use it."),
				alert=True,
			)
