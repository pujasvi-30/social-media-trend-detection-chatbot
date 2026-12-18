import json
import http.client
import os
import sys
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
os.environ["MEDALERT_KNOWLEDGE_PATH"] = str(ROOT / "tests" / "fixtures" / "knowledge.json")
os.environ["MEDALERT_PIPELINE_DATA"] = str(ROOT / "tests" / "fixtures")
os.environ.pop("GEMINI_API_KEY", None)
os.environ.pop("GOOGLE_API_KEY", None)
sys.path.insert(0, str(ROOT))

import app


class QuietHandler(app.Handler):
    def log_message(self, fmt, *args):
        pass


class MedAlertHTTPTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), QuietHandler)
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def get_json(self, path):
        with urlopen(self.base + path, timeout=3) as response:
            self.assertEqual(response.headers.get_content_type(), "application/json")
            return response.status, json.load(response)

    def test_core_get_endpoints(self):
        status, health = self.get_json("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")
        self.assertEqual(self.get_json("/api/signals")[1]["total"], 2)
        self.assertEqual(self.get_json("/api/candidates")[1]["total"], 2)
        self.assertEqual(self.get_json("/api/signals/SIG-LANTUS")[1]["signal_id"], "SIG-LANTUS")
        self.assertEqual(self.get_json("/api/candidates/EP-TOUJEO")[1]["episode_id"], "EP-TOUJEO")

    def test_chat_endpoint_preserves_product(self):
        request = Request(
            self.base + "/api/chat",
            data=json.dumps({"question": "Toujeo"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urlopen(request, timeout=3) as response:
            result = json.load(response)
        self.assertEqual(result["cited_episode_ids"], ["EP-TOUJEO"])
        self.assertEqual(result["cited_signal_ids"], [])

    def test_unknown_routes_and_traversal_are_blocked(self):
        for path in ("/api/signals/UNKNOWN", "/%2e%2e/app.py"):
            with self.assertRaises(HTTPError) as caught:
                urlopen(self.base + path, timeout=3)
            self.assertEqual(caught.exception.code, 404)

    def test_frontend_assets_are_served(self):
        with urlopen(self.base + "/", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(), "text/html")
        with urlopen(self.base + "/app.js", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertIn("javascript", response.headers.get_content_type())

    def test_post_without_content_length_returns_411(self):
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.server.server_port, timeout=3
        )
        connection.putrequest("POST", "/api/chat")
        connection.endheaders()
        response = connection.getresponse()
        self.assertEqual(response.status, 411)
        connection.close()


if __name__ == "__main__":
    unittest.main()
