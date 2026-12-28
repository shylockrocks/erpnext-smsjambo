## SmsJambo SMS for ERPNext

Send SMS to your customers in Uganda straight from ERPNext, through [SmsJambo](https://smsjambo.com).

Once it is set up, everything in ERPNext that sends SMS goes through your SmsJambo account:

- **Notifications** with the SMS channel: invoice reminders, order updates, payment receipts, anything you set up in Notification.
- **SMS Center**: messages to all customers, suppliers, contacts, leads or employees.
- **Send SMS** buttons on documents such as Sales Order, Sales Invoice and Delivery Note.
- **Your own code**, through `smsjambo.sms.send()` on the server or `smsjambo.api.send_sms` from the browser.

Messages are charged to your SmsJambo balance at your SmsJambo price, and go out with your account's approved sender ID.

![SmsJambo Settings](docs/screenshot-settings.png)

![SmsJambo Log](docs/screenshot-log.png)

### What you need

- ERPNext / Frappe version 15 or 16 (version 14 should work too).
- A SmsJambo account with some balance: sign up at [wave.smsjambo.com](https://wave.smsjambo.com).
- Your SmsJambo API key: in SmsJambo open **Developers** and copy the key.

### Install

On Frappe Cloud, add **SmsJambo SMS** to your site from the Marketplace.

On your own server:

```bash
bench get-app https://github.com/shylockrocks/erpnext-smsjambo.git
bench --site your-site.example.com install-app smsjambo
bench --site your-site.example.com migrate
```

### Set up

1. In ERPNext, search for **SmsJambo Settings**.
2. Tick **Enable SmsJambo** and paste your **API Key**. Leave the API address as it is, unless your SmsJambo partner gave you another one.
3. Leave **Send all ERPNext SMS through SmsJambo** ticked, and save.
4. Click **Check Connection and Balance**. Your SmsJambo balance appears.
5. Optionally, enter your own number under **Send a Test SMS** and send one. A test SMS is charged like any other.

Every message is listed in **SmsJambo Log** with its status, the numbers, and SmsJambo's reference, which you can look up in SmsJambo for delivery reports.

### How it works

- **Frappe 16 and later**: the app takes over Frappe's SMS sending through the official `send_sms` hook. All the numbers of one message go to SmsJambo in a single request. Errors come back in plain words (for example "Insufficient balance"), and each send is logged. Your API key stays in SmsJambo Settings, encrypted.
- **Frappe 14 and 15**: these versions have no such hook. When you save SmsJambo Settings, the app fills in the standard **SMS Settings** for you: gateway address, parameters and the Authorization header. Frappe then sends each number through SmsJambo. Untick **Enable SmsJambo**, or uninstall the app, and those SMS Settings are cleared again. Another gateway you had set up yourself is never touched unless you switch SmsJambo on.

Phone numbers can be stored in any common form: `0772 123 456`, `772123456`, `256772123456` or `+256 772 123 456`. SmsJambo sends to Ugandan numbers; numbers from other countries are refused.

Requests to SmsJambo carry an idempotency key. If the connection drops and the app retries, SmsJambo sends and charges the message only once.

### From your own code

```python
from smsjambo.sms import send

send(["0772123456", "0701234567"], "Your order SO-0042 is ready for collection.")
# {"ok": True, "status": "submitted", "reference": "...", "success_count": 2, "failed_count": 0, ...}
```

```javascript
frappe.call("smsjambo.api.send_sms", {
	recipients: ["0772123456"],
	message: "Hello from ERPNext",
});
```

The browser method is open to System Managers and to the roles allowed in SMS Settings, as with Frappe's own Send SMS.

### Troubleshooting

| Message | What to do |
|---|---|
| SmsJambo did not accept the API key | Copy the key again from SmsJambo → Developers. |
| Insufficient balance | Top up your SmsJambo account. |
| Could not reach SmsJambo | The ERPNext server has no internet connection to wave.smsjambo.com. |
| Too many requests in a minute | SmsJambo takes up to 120 requests a minute per account. On Frappe 15, SMS Center sends one request per number, so send large lists in SmsJambo itself or upgrade to Frappe 16. |

### Development

The tests run without a Frappe site, using a small stand-in for Frappe in `tests/fake_frappe`:

```bash
pip install requests pytest ruff
ruff check .
pytest -q
```

### Support

support@smsjambo.com · [smsjambo.com](https://smsjambo.com)

### License

MIT
