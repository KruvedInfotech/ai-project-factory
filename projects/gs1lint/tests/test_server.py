from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gs1lint.server import Handler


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
        self.assertIn(b"Gs1Lint", data)

    def test_presets_include_case_dated(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["profiles"]]
        self.assertIn("case_dated", ids)
        self.assertIn("sscc_pallet", ids)

    def test_lint_api_accepts_case_ok(self) -> None:
        payload = {
            "desk": {"id": "RECV-1", "preset": "case_dated", "as_of": "2026-12-05"},
            "expected": [
                {
                    "sku": "MILK-12",
                    "gtin": "00314141999995",
                    "lot": "LOT42",
                    "expected_scans": 1,
                }
            ],
            "scans": [
                {
                    "scan_id": "S-01",
                    "sku": "MILK-12",
                    "payload": "(01)00314141999995(13)261101(17)270315(10)LOT42",
                }
            ],
        }
        status, data = self._request("POST", "/api/lint", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_ok"])
        self.assertEqual(result["accepted"], 1)
        self.assertEqual(result["decisions"][0]["reason"], "in_spec")

    def test_bad_payload_is_400(self) -> None:
        status, data = self._request("POST", "/api/lint", b"{}")
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(data))

    def test_examples_list(self) -> None:
        status, data = self._request("GET", "/api/examples")
        self.assertEqual(status, 200)
        names = json.loads(data)
        self.assertIn("case-ok.json", names)
        self.assertIn("sscc-pallet.json", names)
