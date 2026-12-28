// Copyright (c) 2026, SmsJambo and contributors
// For license information, please see license.txt

frappe.listview_settings["SmsJambo Log"] = {
	get_indicator(doc) {
		const colours = { Sent: "green", "Partly sent": "orange", Queued: "blue", Failed: "red" };
		return [__(doc.status), colours[doc.status] || "gray", "status,=," + doc.status];
	},
};
