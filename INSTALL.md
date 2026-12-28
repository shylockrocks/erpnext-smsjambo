## Installing on your own server

For sites you host yourself with bench (Frappe Cloud users add the app from the Marketplace instead):

```bash
bench get-app https://github.com/shylockrocks/erpnext-smsjambo.git
bench --site your-site.example.com install-app smsjambo
bench --site your-site.example.com migrate
```

Then follow **Set up** in the [README](README.md).
