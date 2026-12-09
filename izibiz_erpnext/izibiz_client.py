# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

"""İzibiz REST client: authentication and authorised requests.

Token: ``POST {base_url}/v1/auth/token`` with ``{"username", "password"}``; the response carries
``data.accessToken`` and ``data.validity`` (e.g. "2026-07-14 22:25:08"). The token is cached per
company in Redis until shortly before it expires and sent as ``Authorization: Bearer <token>``.
Credentials and tokens are never logged or put into error messages.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

import frappe
import requests
from frappe import _
from frappe.utils import get_datetime, now_datetime

SETTINGS_DOCTYPE = "Izibiz Company Settings"
AUTH_PATH = "/v1/auth/token"
REQUEST_TIMEOUT = 30  # seconds
# Renew this long before İzibiz's stated expiry, so a request never carries an expiring token.
EXPIRY_MARGIN = timedelta(minutes=5)
# Used when the response has no parseable validity; İzibiz sessions last about 8 hours.
DEFAULT_LIFETIME = timedelta(hours=7)


def token_cache_key(company: str) -> str:
	return f"izibiz_erpnext:token:{company}"


def clear_token(company: str) -> None:
	"""Forget the company's cached token; the next request logs in again."""
	frappe.cache.delete_value(token_cache_key(company))


@dataclass(frozen=True)
class Token:
	value: str
	valid_until: datetime


class IzibizClient:
	def __init__(self, company: str, base_url: str, username: str, password: str) -> None:
		self.company = company
		self.base_url = base_url.rstrip("/")
		self.username = username
		self.password = password

	@classmethod
	def for_company(cls, company: str) -> IzibizClient:
		"""Client built from the company's Izibiz Company Settings and its server's address."""
		if not frappe.db.exists(SETTINGS_DOCTYPE, company):
			frappe.throw(_("{0} için İzibiz ayarı yok.").format(company))
		settings = frappe.get_doc(SETTINGS_DOCTYPE, company)
		password = settings.get_password("password", raise_exception=False)
		if not settings.username or not password:
			frappe.throw(_("İzibiz kullanıcı adı ve şifresi {0} için girilmemiş.").format(company))
		from izibiz_erpnext.izibiz_erpnext.doctype.izibiz_settings.izibiz_settings import service_urls

		return cls(company, service_urls(settings.environment)["rest"], settings.username, password)

	# Token ---------------------------------------------------------------------------------

	def _cache_key(self) -> str:
		return token_cache_key(self.company)

	def get_token(self) -> str:
		"""A valid token from the cache, or a new one."""
		cached = frappe.cache.get_value(self._cache_key())
		if cached and get_datetime(cached["valid_until"]) > now_datetime():
			return cached["value"]
		return self.authenticate().value

	def authenticate(self) -> Token:
		"""Log in to İzibiz, cache and return the token."""
		data = self._post_json(AUTH_PATH, {"username": self.username, "password": self.password})
		value = (data.get("data") or {}).get("accessToken")
		if not value:
			frappe.throw(_("İzibiz oturum yanıtında erişim anahtarı yok."), title=_("İzibiz"))
		token = Token(value=value, valid_until=self._valid_until((data.get("data") or {}).get("validity")))
		seconds = int((token.valid_until - now_datetime()).total_seconds())
		if seconds > 0:
			frappe.cache.set_value(
				self._cache_key(),
				{"value": token.value, "valid_until": token.valid_until.isoformat(sep=" ")},
				expires_in_sec=seconds,
			)
		return token

	def clear_token(self) -> None:
		clear_token(self.company)

	@staticmethod
	def _valid_until(validity: Any) -> datetime:
		try:
			expires = get_datetime(validity) if validity else None
		except Exception:
			expires = None
		if not expires:
			return now_datetime() + DEFAULT_LIFETIME
		return expires - EXPIRY_MARGIN

	# Requests ------------------------------------------------------------------------------

	def request(self, method: str, path: str, **kwargs: Any) -> requests.Response:
		"""An authorised request; on 401 the token is renewed once and the request repeated."""
		response = self._send(method, path, self.get_token(), **kwargs)
		if response.status_code == 401:
			self.clear_token()
			response = self._send(method, path, self.authenticate().value, **kwargs)
		self._raise_for_status(response)
		return response

	def _send(self, method: str, path: str, token: str, **kwargs: Any) -> requests.Response:
		headers = {**kwargs.pop("headers", {}), "Authorization": f"Bearer {token}"}
		try:
			return requests.request(
				method, self.base_url + path, headers=headers, timeout=REQUEST_TIMEOUT, **kwargs
			)
		except requests.RequestException as e:
			frappe.throw(_("İzibiz'e bağlanılamadı: {0}").format(type(e).__name__), title=_("İzibiz"))

	def _post_json(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
		try:
			response = requests.post(self.base_url + path, json=body, timeout=REQUEST_TIMEOUT)
		except requests.RequestException as e:
			frappe.throw(_("İzibiz'e bağlanılamadı: {0}").format(type(e).__name__), title=_("İzibiz"))
		self._raise_for_status(response)
		try:
			return response.json()
		except ValueError:
			frappe.throw(_("İzibiz beklenmeyen bir yanıt döndü."), title=_("İzibiz"))

	@staticmethod
	def _raise_for_status(response: requests.Response) -> None:
		if response.ok:
			return
		message = ""
		try:
			body = response.json()
			message = body.get("message") or body.get("error") or ""
		except ValueError:
			pass
		frappe.throw(
			_("İzibiz isteği başarısız (HTTP {0}). {1}").format(response.status_code, message).strip(),
			title=_("İzibiz"),
		)
