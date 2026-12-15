from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chillpull.server import Handler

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
        self.assertIn(b"ChillPull", data)
        self.assertIn(b"Run plan", data)

    def test_presets_include_blast_and_chill(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["cells"]]
        self.assertIn("blast_std", ids)
        self.assertIn("blast_deep", ids)
        self.assertIn("chill_cook", ids)
        self.assertIn("spiral_iqf", ids)
        self.assertIn("plate_block", ids)
        self.assertIn("metal_detect", body["holds"])
        self.assertIn("cross_contam", body["holds"])

    def test_plan_api_accepts_poultry_carton(self) -> None:
        payload = json.loads((EXAMPLES / "poultry-carton.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_ok"])
        self.assertEqual(result["lots"][0]["duration_min"], 118.7)
        self.assertEqual(result["lots"][0]["action"], "wait")

    def test_plan_api_flags_unsafe_cook_chill(self) -> None:
        payload = json.loads((EXAMPLES / "cook-chill-unsafe.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["status"], "unsafe")
        self.assertEqual(result["lots"][0]["action"], "dump")

    def test_plan_api_mixed_pull_order(self) -> None:
        payload = json.loads((EXAMPLES / "mixed-cell.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["pull_order"], ["L-LATE", "L-READY", "L-WATCH", "L-OK"])
        self.assertEqual(result["blocked"], ["L-HOLD", "L-RTE"])
        self.assertEqual(result["queued"], ["L-WAIT"])

    def test_bad_payload_is_400(self) -> None:
        status, data = self._request("POST", "/api/plan", b"{}")
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(data))

    def test_examples_list(self) -> None:
        status, data = self._request("GET", "/api/examples")
        self.assertEqual(status, 200)
        names = json.loads(data)
        self.assertIn("poultry-carton.json", names)
        self.assertIn("mixed-cell.json", names)
        self.assertIn("cook-chill-unsafe.json", names)
