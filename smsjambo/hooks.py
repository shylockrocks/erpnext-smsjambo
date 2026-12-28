app_name = "smsjambo"
app_title = "SmsJambo SMS"
app_publisher = "SmsJambo"
app_description = "Send SMS to your customers in Uganda from ERPNext through SmsJambo"
app_email = "support@smsjambo.com"
app_license = "mit"

# Frappe 16+ hands every SMS to this method (Notifications, SMS Center, "Send SMS").
# On Frappe 14/15 the app fills in SMS Settings instead (see smsjambo/sms.py).
send_sms = "smsjambo.sms.send_sms"

before_uninstall = "smsjambo.sms.before_uninstall"
