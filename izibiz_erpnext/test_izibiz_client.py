# Copyright (c) 2026, Framras AS and contributors
# For license information, please see license.txt

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import frappe
import requests
from frappe.tests import UnitTestCase

from izibiz_erpnext.izibiz_client import EXPIRY_MARGIN, IzibizClient, token_cache_key
from izibiz_erpnext.testing import PASSWORD, USERNAME

MODULE = "izibiz_erpnext.izibiz_client"
NOW = datetime(2026, 11, 28, 12, 0, 0)


def _response(status: int = 200, body: dict | None = None) -> MagicMock:
	response = MagicMock()
	response.status_code = status
	response.ok = 200 <= status < 300
	response.json.return_value = body if body is not None else {}
	return response


def _login(token: str = "tok-1", validity: str | None = "2026-11-28 20:00:00") -> MagicMock:
	return _response(200, {"data": {"accessToken": token, "validity": validity}})


class FakeCache:
	def __init__(self) -> None:
		self.store: dict[str, object] = {}

	def get_value(self, key: str) -> object:
		return self.store.get(key)

	def set_value(self, key: str, value: object, expires_in_sec: int | None = None) -> None:
		self.store[key] = value

	def delete_value(self, key: str) -> None:
		self.store.pop(key, None)


class IzibizClientCase(UnitTestCase):
	def setUp(self) -> None:
		self.cache = FakeCache()
		for target, value in (
			(f"{MODULE}.frappe.cache", self.cache),
			(f"{MODULE}.now_datetime", lambda: NOW),
		):
			patcher = patch(target, value)
			patcher.start()
			self.addCleanup(patcher.stop)
		self.client = IzibizClient("Test Co", "https://apitest.izibiz.com.tr/", USERNAME, PASSWORD)


class TestAuthentication(IzibizClientCase):
	def test_login_posts_credentials_and_caches_token(self) -> None:
		with patch(f"{MODULE}.requests.post", return_value=_login()) as post:
			token = self.client.authenticate()

		post.assert_called_once_with(
			"https://apitest.izibiz.com.tr/v1/auth/token",
			json={"username": USERNAME, "password": PASSWORD},
			timeout=30,
		)
		self.assertEqual(token.value, "tok-1")
		self.assertEqual(token.valid_until, datetime(2026, 11, 28, 20, 0, 0) - EXPIRY_MARGIN)
		self.assertEqual(self.cache.store[token_cache_key("Test Co")]["value"], "tok-1")

	def test_cached_token_is_reused(self) -> None:
		with patch(f"{MODULE}.requests.post", return_value=_login()) as post:
			first = self.client.get_token()
			second = self.client.get_token()

		self.assertEqual(first, second)
		post.assert_called_once()

	def test_expired_token_logs_in_again(self) -> None:
		self.cache.store[token_cache_key("Test Co")] = {
			"value": "old",
			"valid_until": (NOW - timedelta(seconds=1)).isoformat(sep=" "),
		}
		with patch(f"{MODULE}.requests.post", return_value=_login("new")):
			self.assertEqual(self.client.get_token(), "new")

	def test_missing_validity_uses_default_lifetime(self) -> None:
		with patch(f"{MODULE}.requests.post", return_value=_login(validity=None)):
			token = self.client.authenticate()
		self.assertEqual(token.valid_until, NOW + timedelta(hours=7))

	def test_wrong_credentials_throw_without_leaking_password(self) -> None:
		with patch(f"{MODULE}.requests.post", return_value=_response(401, {"message": "Hatalı kullanıcı"})):
			with self.assertRaises(frappe.ValidationError) as raised:
				self.client.authenticate()
		self.assertIn("401", str(raised.exception))
		self.assertNotIn(PASSWORD, str(raised.exception))

	def test_network_error_throws(self) -> None:
		with patch(f"{MODULE}.requests.post", side_effect=requests.ConnectionError("down")):
			with self.assertRaises(frappe.ValidationError):
				self.client.authenticate()

	def test_response_without_token_throws(self) -> None:
		with patch(f"{MODULE}.requests.post", return_value=_response(200, {"data": {}})):
			with self.assertRaises(frappe.ValidationError):
				self.client.authenticate()


class TestAuthorisedRequests(IzibizClientCase):
	def test_bearer_header_is_sent(self) -> None:
		with (
			patch(f"{MODULE}.requests.post", return_value=_login()),
			patch(f"{MODULE}.requests.request", return_value=_response(200)) as request,
		):
			self.client.request("GET", "/v1/einvoices/outbox")

		_args, kwargs = request.call_args
		self.assertEqual(kwargs["headers"]["Authorization"], "Bearer tok-1")
		self.assertEqual(request.call_args.args, ("GET", "https://apitest.izibiz.com.tr/v1/einvoices/outbox"))

	def test_401_renews_token_once_and_retries(self) -> None:
		with (
			patch(f"{MODULE}.requests.post", side_effect=[_login("tok-1"), _login("tok-2")]) as post,
			patch(f"{MODULE}.requests.request", side_effect=[_response(401), _response(200)]) as request,
		):
			self.client.request("GET", "/v1/einvoices/outbox")

		self.assertEqual(post.call_count, 2)
		self.assertEqual(request.call_args_list[1].kwargs["headers"]["Authorization"], "Bearer tok-2")

	def test_second_401_is_reported(self) -> None:
		with (
			patch(f"{MODULE}.requests.post", side_effect=[_login("tok-1"), _login("tok-2")]),
			patch(f"{MODULE}.requests.request", side_effect=[_response(401), _response(401)]),
		):
			with self.assertRaises(frappe.ValidationError):
				self.client.request("GET", "/v1/einvoices/outbox")
