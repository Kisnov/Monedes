import asyncio
import time
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException

import app


class AccessTest(unittest.TestCase):
    def setUp(self):
        self.key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        client = self.enterContext(patch.object(app, "keys"))
        client.get_signing_key_from_jwt.return_value.key = self.key.public_key()
        self.enterContext(patch.multiple(app, issuer="https://example.test", audience="demo",
                                         owners={"one@example.test", "two@example.test"}))
        now = int(time.time())
        self.claims = dict(iss=app.issuer, aud=app.audience, email="one@example.test", iat=now, exp=now+120)

    def verify(self, **claims):
        token = jwt.encode({**self.claims, **claims}, self.key, algorithm="RS256")
        return app.get_api_key(SimpleNamespace(headers={"Cf-Access-Jwt-Assertion": token}))

    def test_allowed_users(self):
        for email in app.owners:
            self.assertEqual(self.verify(email=email), email)

    def test_wrong_user_or_claims(self):
        for claims in (dict(email="other@example.test"), dict(aud="other"), dict(iss="other"), dict(exp=1)):
            with self.subTest(claims=claims), self.assertRaises(HTTPException) as error:
                self.verify(**claims)
            self.assertEqual(error.exception.status_code, 403)

    def test_no_fallback_to_local_key(self):
        with patch.object(app, "API_KEY", "demo"), self.assertRaises(HTTPException) as error:
            app.get_api_key(SimpleNamespace(headers={}), "demo")
        self.assertEqual(error.exception.status_code, 403)


class CacheTest(unittest.TestCase):
    def test_revalidate_entry_points_without_disabling_asset_cache(self):
        for path in ("/", "/index.html", "/sw.js", "/api/coins", "/assets/index-demo.js"):
            with self.subTest(path=path):
                request = SimpleNamespace(method="GET", query_params={}, url=SimpleNamespace(path=path))
                response = asyncio.run(app.private_api(request, AsyncMock(return_value=app.Response())))
                expected = None if path.startswith("/assets/") else "private, no-store"
                self.assertEqual(response.headers.get("Cache-Control"), expected)
