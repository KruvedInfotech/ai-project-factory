from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from strapcheck.server import Handler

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
        self.assertIn(b"StrapCheck", data)
        self.assertIn(b"Run plan", data)
        self.assertIn(b'data-k="closed_at"', data)
        self.assertIn(b'data-k="stations"', data)
        self.assertIn(b"deskExtra", data)

    def test_presets_include_lanes(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["lanes"]]
        self.assertIn("dry_dc", ids)
        self.assertIn("export_box", ids)
        self.assertIn("lumber_yard", ids)
        self.assertIn("brick_mill", ids)
        self.assertIn("coil_pad", ids)
        self.assertIn("machine", body["methods"])
        self.assertIn("hand", body["methods"])
        self.assertIn("pet", [item["id"] for item in body["materials"]])
        self.assertIn("steel", [item["id"] for item in body["materials"]])
        self.assertIn("friction", body["seals"])
        self.assertIn("export", body["destinations"])
        self.assertIn("sla", body["customer_classes"])

    def test_plan_api_accepts_dry_ok(self) -> None:
        payload = json.loads((EXAMPLES / "dry-ok.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_ok"])
        self.assertEqual(result["pallets"][0]["action"], "ship")

    def test_plan_api_flags_restrap(self) -> None:
        payload = json.loads((EXAMPLES / "broken-restrap.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(result["status"], "restrap")
        self.assertEqual(result["pallets"][0]["action"], "restrap")

    def test_plan_api_mixed_station_order(self) -> None:
        payload = json.loads((EXAMPLES / "mixed-lane.json").read_text(encoding="utf-8"))
        status, data = self._request("POST", "/api/plan", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertEqual(set(result["station_order"]), {"P-HOLD", "P-RESTRAP"})
        self.assertEqual(result["holds"], ["P-HOLD"])
        self.assertEqual(result["restraps"], ["P-RESTRAP"])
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
        self.assertIn("dry-ok.json", names)
        self.assertIn("mixed-lane.json", names)
        self.assertIn("slot-block.json", names)
        self.assertIn("export-ok.json", names)
        self.assertIn("lumber-ok.json", names)
