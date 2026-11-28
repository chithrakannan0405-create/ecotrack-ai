"""Live HTTP server verification tests against a real Werkzeug/Flask WSGI server."""

import json
from pathlib import Path
import tempfile
import threading
import unittest
import urllib.request
from werkzeug.serving import make_server

from app import create_app
from app.db import init_sqlite_db
from database.seed_helper import seed_sample_data


class LiveHttpServerTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "live_test.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.app = create_app(
            {
                "TESTING": False,
                "SECRET_KEY": "live-http-test-secret",
                "DB_BACKEND": "sqlite",
                "SQLITE_PATH": str(self.db_path),
                "UPLOAD_FOLDER": str(self.upload_dir),
                "MODEL_PATH": str(Path(self.tmp_dir.name) / "missing.keras"),
            }
        )
        schema_path = Path(__file__).resolve().parent.parent / "database" / "sqlite_schema.sql"
        with self.app.app_context():
            init_sqlite_db(schema_path)
            seed_sample_data()

        self.server = make_server("127.0.0.1", 0, self.app)
        self.port = self.server.server_port
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self.tmp_dir.cleanup()

    def test_frontend_assets_and_api_roundtrip(self):
        for path in [
            "/",
            "/static/css/styles.css",
            "/static/js/api.js",
            "/static/js/charts.js",
            "/static/js/app.js",
        ]:
            with urllib.request.urlopen(f"{self.base_url}{path}") as resp:
                self.assertEqual(resp.status, 200)
                body = resp.read().decode("utf-8")
                if path == "/":
                    self.assertIn("EcoTrack AI", body)
                    self.assertIn("view-dashboard", body)

        # Login over live HTTP
        req = urllib.request.Request(
            f"{self.base_url}/api/auth/login",
            data=json.dumps({"email": "admin@ecotrack.local", "password": "Admin@123"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as resp:
            self.assertEqual(resp.status, 200)
            token = json.loads(resp.read().decode("utf-8"))["token"]

        # Fetch dashboard summary over live HTTP
        dash_req = urllib.request.Request(
            f"{self.base_url}/api/dashboard/summary",
            headers={"Authorization": f"Bearer {token}"},
        )
        with urllib.request.urlopen(dash_req) as resp:
            self.assertEqual(resp.status, 200)
            dash = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(dash["kpis"]["total_reports"], 7)


if __name__ == "__main__":
    unittest.main()
