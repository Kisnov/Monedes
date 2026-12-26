import json
import os
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from fastapi import HTTPException

import numista


class NumistaTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, NUMISTA_API_KEY="fixture"))
        self.https = self.enterContext(patch.object(numista, "HTTPSConnection"))
        self.conn = self.https.return_value
        self.response = self.conn.getresponse.return_value.__enter__.return_value
        self.response.status = 200

    def reply(self, body):
        self.response.read.return_value = json.dumps(body).encode()

    def test_search_only_sends_query(self):
        self.reply({"count": 100, "types": [
            {"id": 8, "title": "Mostra", "issuer": {"name": "Prova"}, "obverse": {"picture": "x"}}
        ] * 15})
        data = numista.search("  à & b  ")
        self.assertEqual((data["count"], len(data["types"])), (100, 12))
        self.assertEqual(data["types"][0], dict(id=8, title="Mostra", country="Prova",
                                                min_year=None, max_year=None))
        self.https.assert_called_once_with("api.numista.com", timeout=8)
        method, url = self.conn.request.call_args.args
        self.assertEqual((method, urlsplit(url).path), ("GET", "/v3/types"))
        self.assertEqual(parse_qs(urlsplit(url).query),
                         dict(lang=["es"], q=["à & b"], object_type=["147"], count=["12"]))
        self.assertEqual(self.conn.request.call_args.kwargs["headers"], {"Numista-API-Key": "fixture"})

    def test_detail_fields(self):
        self.reply(dict(id=7, title="A", composition={"text": "Plata"}, weight=2.1, size=20,
                        shape="Redonda", min_year=1890, grade="MS", comments="ignore"))
        self.assertEqual(numista.detail(7), {"id": 7, "fields": dict(
            title="A", catalognum1="N# 7", material="Plata", weight=2.1, diameter=20)})
        self.reply(dict(id=7, title="A", size=22, shape="Cuadrada"))
        self.assertNotIn("diameter", numista.detail(7)["fields"])

    def test_spanish_denomination(self):
        self.reply(dict(id=7, title="Ejemplo", size=37, shape="Circular",
                        value={"text": "5 pesetas", "numeric_value": 5},
                        references=[{"catalogue": {"code": "KM"}, "number": "655"}]))
        data = numista.detail(7)["fields"]
        self.assertEqual((data["value"], data["unit"], data["diameter"], data["catalognum2"]),
                         (5, "pesetas", 37, "KM# 655"))
        self.reply(dict(id=7, title="A", value={"text": "10 céntimos", "numeric_value": 0.1}))
        self.assertNotIn("value", numista.detail(7)["fields"])

    def test_issues(self):
        self.reply([dict(id=4, year=1370, gregorian_year=1951, mint_letter="B"),
                    dict(id=5, min_year=1940, max_year=1942, comment="Prova")])
        self.assertEqual(numista.issues(7)["issues"], [
            dict(id=4, year=1951, mintmark="B", comment=None),
            dict(id=5, year=None, mintmark=None, comment="Prova")])
        self.assertEqual(self.conn.request.call_args.args[1], "/v3/types/7/issues?lang=es")

    def test_no_request(self):
        with self.assertRaises(HTTPException) as error:
            numista.search("   ")
        self.assertEqual(error.exception.status_code, 422)
        del os.environ["NUMISTA_API_KEY"]
        with self.assertRaises(HTTPException) as error:
            numista.detail(7)
        self.assertEqual(error.exception.detail, "numista_not_configured")
        self.https.assert_not_called()

    def test_upstream_errors(self):
        for status, expected in [(400, 422), (401, 503), (403, 503), (404, 404),
                                 (429, 429), (500, 502), (302, 502)]:
            self.response.status = status
            with self.assertRaises(HTTPException) as error:
                numista.detail(7)
            self.assertEqual(error.exception.status_code, expected)
        self.response.read.assert_not_called()
        self.conn.request.side_effect = TimeoutError()
        with self.assertRaises(HTTPException) as error:
            numista.search("test")
        self.assertEqual(error.exception.status_code, 504)

    def test_bad_response(self):
        for raw in (b"{}", b"invalid", b'{"id":8,"title":"B"}', b"x" * (numista.MAX_BYTES + 1)):
            self.response.read.return_value = raw
            with self.assertRaises(HTTPException) as error:
                numista.detail(7)
            self.assertEqual(error.exception.status_code, 502)
