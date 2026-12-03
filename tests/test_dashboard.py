import json
import threading
import unittest
import urllib.request

from ai_failover import Router
from ai_failover.providers import OpenAICompatible
from ai_failover.server import make_server


class DashboardTests(unittest.TestCase):
    def test_dashboard_and_status(self):
        router = Router([OpenAICompatible("a", "m", "k", "http://127.0.0.1:9/v1")])
        srv = make_server(router, "127.0.0.1", 0)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            html = urllib.request.urlopen(f"http://127.0.0.1:{port}/dashboard").read().decode()
            self.assertIn("AI Failover Gateway", html)
            status = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{port}/status").read())
            self.assertEqual(status[0]["name"], "a")
        finally:
            srv.shutdown()


if __name__ == "__main__":
    unittest.main()
