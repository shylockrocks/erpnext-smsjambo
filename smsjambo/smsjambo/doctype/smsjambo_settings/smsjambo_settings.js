// Copyright (c) 2026, SmsJambo and contributors
// For license information, please see license.txt

frappe.ui.form.on("SmsJambo Settings", {
	refresh(frm) {
		frm.add_custom_button(__("SmsJambo Log"), () => frappe.set_route("List", "SmsJambo Log"));
		frm.add_custom_button(__("Get an API Key"), () =>
			window.open("https://wave.smsjambo.com/developers", "_blank", "noopener")
		);
	},

	check_connection(frm) {
		if (frm.is_dirty()) {
			frappe.msgprint(__("Save the settings first."));
			return;
		}
		frappe.call({
			method: "smsjambo.api.check_connection",
			freeze: true,
			freeze_message: __("Checking SmsJambo…"),
			callback(r) {
				if (r.message) {
					frm.reload_doc();
					frappe.show_alert({
						message: __("Connected. Balance: {0}", [r.message.balance]),
						indicator: "green",
					});
				}
			},
		});
	},

	send_test(frm) {
		if (frm.is_dirty()) {
			frappe.msgprint(__("Save the settings first."));
			return;
		}
		if (!frm.doc.test_number) {
			frappe.msgprint(__("Enter a phone number for the test."));
			return;
		}
		frappe.confirm(
			__("Send a real SMS to {0}? It is charged to your SmsJambo balance.", [frm.doc.test_number]),
			() =>
				frappe.call({
					method: "smsjambo.api.send_test_sms",
					args: { number: frm.doc.test_number },
					freeze: true,
					freeze_message: __("Sending…"),
					callback(r) {
						if (r.message && r.message.ok) {
							frappe.msgprint({
								title: __("Test SMS sent"),
								message: __("SmsJambo accepted it. Reference: {0}", [r.message.reference || "-"]),
								indicator: "green",
							});
						}
					},
				})
		);
	},
});
