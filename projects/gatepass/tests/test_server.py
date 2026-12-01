from __future__ import annotations

import json
import sys
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from gatepass.server import Handler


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
        self.assertIn(b"GatePass", data)

    def test_presets_include_dry_dc(self) -> None:
        status, data = self._request("GET", "/api/presets")
        self.assertEqual(status, 200)
        body = json.loads(data)
        ids = [item["id"] for item in body["yards"]]
        self.assertIn("dry_dc", ids)

    def test_checkin_api_assigns_a_dock(self) -> None:
        payload = {
            "yard": {"id": "DC-EAST", "preset": "dry_dc"},
            "docks": [{"id": "D1", "commodity": "dry", "kind": "live"}],
            "yard_slots": [],
            "appointments": [
                {
                    "id": "A-1",
                    "carrier": "Swift",
                    "scac": "SWFT",
                    "expected": "08:00",
                    "mode": "live",
                    "commodity": "dry",
                    "duration_min": 45,
                }
            ],
            "arrivals": [
                {
                    "trailer": "TRL-1",
                    "appointment_id": "A-1",
                    "carrier": "Swift",
                    "scac": "SWFT",
                    "arrive": "08:00",
                    "bol": True,
                }
            ],
        }
        status, data = self._request("POST", "/api/checkin", json.dumps(payload).encode())
        self.assertEqual(status, 200)
        result = json.loads(data)
        self.assertTrue(result["all_in"])
        self.assertEqual(result["checked_in"], 1)
        self.assertEqual(result["decisions"][0]["resource_id"], "D1")

    def test_bad_payload_is_400(self) -> None:
        status, data = self._request("POST", "/api/checkin", b"{}")
        self.assertEqual(status, 400)
        self.assertIn("error", json.loads(data))

    def test_examples_list(self) -> None:
        status, data = self._request("GET", "/api/examples")
        self.assertEqual(status, 200)
        names = json.loads(data)
        self.assertIn("on-time-live.json", names)
