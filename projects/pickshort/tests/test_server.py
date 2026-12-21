from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from pickshort.server import Handler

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
        self.assertIn(b"PickShort", data)
        self.assertIn(b"Run plan", data)

    def test_presets_include_floors(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["floors"]]
        self.assertIn("grocery_dc", ids)
        self.assertIn("ecom_fc", ids)
        self.assertIn("pharma_dc", ids)
        self.assertIn("cold_dc", ids)
        self.assertIn("threepl", ids)
        self.assertIn("each", body["uoms"])
        self.assertIn("case", body["uoms"])
        self.assertIn("empty_face", body["reasons"])
        self.assertIn("sla", body["customer_classes"])

    def test_plan_api_accepts_grocery_fill(self) -> None:
        payload = json.loads((EXAMPLES / "grocery-fill.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_ok"])
        self.assertEqual(result["lines"][0]["remaining_min"], 120)
        self.assertEqual(result["lines"][0]["action"], "replen_pick")

    def test_plan_api_flags_count(self) -> None:
        payload = json.loads((EXAMPLES / "empty-count.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["status"], "count")
        self.assertEqual(result["lines"][0]["action"], "freeze_count")

    def test_plan_api_mixed_replen_order(self) -> None:
        payload = json.loads((EXAMPLES / "mixed-wave.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["replen_order"], ["L-FILL"])
        self.assertEqual(result["counts"], ["L-COUNT"])
        self.assertEqual(result["splits"], ["L-SPLIT"])
        self.assertEqual(result["queued"], ["L-WAIT"])
        self.assertEqual(result["drops"], ["L-DROP"])

    def test_bad_payload_is_400(self) -> None:
        status, data = self._request("POST", "/api/plan", b"{}")
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(data))

    def test_unknown_example_is_404(self) -> None:
        status, data = self._request("GET", "/api/examples/not-a-ticket.json")
        self.assertEqual(status, 404)
        self.assertIn("error", json.loads(data))

    def test_examples_list(self) -> None:
        status, data = self._request("GET", "/api/examples")
        self.assertEqual(status, 200)
        names = json.loads(data)
        self.assertIn("grocery-fill.json", names)
        self.assertIn("mixed-wave.json", names)
        self.assertIn("past-cutoff.json", names)
        self.assertIn("slot-block.json", names)
