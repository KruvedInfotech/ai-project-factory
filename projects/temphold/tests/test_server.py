from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from temphold.server import Handler

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _request(self, method: str, path: str, body: bytes | None = None) -> tuple[int, bytes]:
        conn = HTTPConnection("127.0.0.1", self.port, timeout=5)
        headers = {"Content-Type": "application/json"} if body else {}
        conn.request(method, path, body=body, headers=headers)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, data

    def test_home_page_renders(self) -> None:
        status, data = self._request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"TempHold", data)

    def test_presets_include_frozen_and_pharma(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["policies"]]
        self.assertIn("frozen_dc", ids)
        self.assertIn("chilled_dc", ids)
        self.assertIn("pharma_cold", ids)
        band_ids = [item["id"] for item in body["bands"]]
        self.assertIn("frozen", band_ids)
        self.assertIn("pharma_cold", band_ids)

    def test_check_api_accepts_frozen_ok(self) -> None:
        payload = json.loads((EXAMPLES / "frozen-ok.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/check", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_ok"])
        self.assertEqual(result["accepted"], 2)
        self.assertEqual(result["lots"][0]["reason"], "in_spec")

    def test_bad_payload_is_400(self) -> None:
        status, data = self._request("POST", "/api/check", b"{}")
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(data))

    def test_examples_list(self) -> None:
        status, data = self._request("GET", "/api/examples")
        self.assertEqual(status, 200)
        names = json.loads(data)
        self.assertIn("frozen-ok.json", names)
        self.assertIn("pharma-mkt.json", names)
        self.assertIn("logger-gap.json", names)
