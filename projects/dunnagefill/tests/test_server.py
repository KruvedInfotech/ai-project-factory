from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from dunnagefill.server import Handler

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
        self.assertIn(b"DunnageFill", data)
        self.assertIn(b"Run plan", data)
        self.assertIn(b'data-k="closed_at"', data)
        self.assertIn(b'data-k="stations"', data)
        self.assertIn(b"deskExtra", data)

    def test_presets_include_lanes(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["lanes"]]
        self.assertIn("parcel_bench", ids)
        self.assertIn("grocery_dc", ids)
        self.assertIn("export_box", ids)
        self.assertIn("trailer_ftl", ids)
        self.assertIn("ocean_box", ids)
        self.assertIn("air_pillow", [item["id"] for item in body["materials"]])
        self.assertIn("dunnage_bag", [item["id"] for item in body["materials"]])
        self.assertIn("export", body["destinations"])
        self.assertIn("sla", body["customer_classes"])
        self.assertIn("wet", body["moisture"])

    def test_plan_api_accepts_parcel_ok(self) -> None:
        payload = json.loads((EXAMPLES / "parcel-ok.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_ok"])
        self.assertEqual(result["jobs"][0]["action"], "fill")

    def test_plan_api_flags_refill(self) -> None:
        payload = json.loads((EXAMPLES / "short-fill.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["status"], "refill")
        self.assertEqual(result["jobs"][0]["action"], "add_fill")

    def test_plan_api_mixed_station_order(self) -> None:
        payload = json.loads((EXAMPLES / "mixed-lane.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(set(result["station_order"]), {"P-HOLD", "P-REFILL"})
        self.assertEqual(result["holds"], ["P-HOLD"])
        self.assertEqual(result["refills"], ["P-REFILL"])
        self.assertEqual(result["queued"], ["P-WAIT"])
        self.assertEqual(result["rejects"], ["P-REJECT"])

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
        self.assertIn("parcel-ok.json", names)
        self.assertIn("mixed-lane.json", names)
        self.assertIn("slot-block.json", names)
        self.assertIn("trailer-ok.json", names)
        self.assertIn("grocery-ok.json", names)
