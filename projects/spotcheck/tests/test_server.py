from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from spotcheck.server import Handler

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
        self.assertIn(b"SpotCheck", data)
        self.assertIn(b"Run plan", data)

    def test_presets_include_pads(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["pads"]]
        self.assertIn("dry_pad", ids)
        self.assertIn("chill_pad", ids)
        self.assertIn("freeze_pad", ids)
        self.assertIn("produce_pad", ids)
        self.assertIn("pharma_pad", ids)
        self.assertIn("pending_coa", body["hold_reasons"])
        self.assertIn("vendor_watch", body["hold_reasons"])

    def test_plan_api_accepts_grocery_clear(self) -> None:
        payload = json.loads((EXAMPLES / "grocery-clear.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_ok"])
        self.assertEqual(result["lots"][0]["remaining_min"], 1440)
        self.assertEqual(result["lots"][0]["action"], "putaway")

    def test_plan_api_flags_temp_abuse(self) -> None:
        payload = json.loads((EXAMPLES / "temp-abuse.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["status"], "reject")
        self.assertEqual(result["lots"][0]["action"], "dump")

    def test_plan_api_mixed_putaway_order(self) -> None:
        payload = json.loads((EXAMPLES / "mixed-pad.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["release_order"], ["L-REL"])
        self.assertEqual(result["chase"], ["L-LATE", "L-WATCH"])
        self.assertEqual(result["sort"], ["L-Q"])
        self.assertEqual(result["returns"], ["L-REJ"])
        self.assertEqual(result["queued"], ["L-WAIT"])

    def test_bad_payload_is_400(self) -> None:
        status, data = self._request("POST", "/api/plan", b"{}")
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(data))

    def test_examples_list(self) -> None:
        status, data = self._request("GET", "/api/examples")
        self.assertEqual(status, 200)
        names = json.loads(data)
        self.assertIn("grocery-clear.json", names)
        self.assertIn("mixed-pad.json", names)
        self.assertIn("temp-abuse.json", names)
