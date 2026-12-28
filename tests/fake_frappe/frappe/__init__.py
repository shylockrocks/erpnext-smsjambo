"""A tiny stand-in for Frappe, enough to test this app's logic without a site.
It records messages and saved documents instead of touching a database."""

import json as _json

__version__ = "15.0.0"
messages: list = []
logs: list = []
errors: list = []
docs: dict = {}
roles: list = ["System Manager"]


class ValidationError(Exception):
	pass


class PermissionError(Exception):
	pass


class _Session:
	user = "admin@example.com"


session = _Session()


def _(text):
	return text


def throw(message, exc=ValidationError, title=None):
	if isinstance(exc, str):
		exc = ValidationError
	raise exc(message)


def msgprint(message, **kw):
	messages.append(message)


def log_error(title=None, message=None):
	errors.append(title)


def safe_decode(v):
	return v.decode() if isinstance(v, bytes) else v


def parse_json(v):
	return _json.loads(v)


def whitelist(**kw):
	return lambda f: f


def only_for(r):
	if r not in roles:
		raise PermissionError(r)


def get_roles():
	return roles


def get_doc(arg, name=None):
	if isinstance(arg, dict):
		return _NewDoc(arg)
	return docs[arg]


get_cached_doc = get_doc
get_single = get_doc


class _NewDoc(dict):
	def insert(self, ignore_permissions=False):
		logs.append(dict(self))
		return self


class _DB:
	def get_single_value(self, doctype, field):
		return getattr(docs[doctype], field, None)

	def set_single_value(self, doctype, values):
		for k, v in values.items():
			setattr(docs[doctype], k, v)


db = _DB()


def reset():
	messages.clear()
	logs.clear()
	errors.clear()
	docs.clear()
	roles[:] = ["System Manager"]


from frappe import utils
