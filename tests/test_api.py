"""End-to-end Flask API integration tests using an isolated SQLite database."""

import io
from pathlib import Path
import tempfile
import unittest
from PIL import Image

from app import create_app
from app.db import init_sqlite_db
from database.seed_helper import seed_sample_data


def _make_png_bytes(color=(16, 185, 129)) -> io.BytesIO:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=color).save(buf, format="PNG")
    buf.seek(0)
    return buf


class EcoTrackApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp_dir.name) / "test_ecotrack.db"
        self.upload_dir = Path(self.tmp_dir.name) / "uploads"
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret-key-ecotrack",
                "DB_BACKEND": "sqlite",
                "SQLITE_PATH": str(self.db_path),
                "UPLOAD_FOLDER": str(self.upload_dir),
                "MODEL_PATH": str(Path(self.tmp_dir.name) / "nonexistent.keras"),
            }
        )
        schema_path = Path(__file__).resolve().parent.parent / "database" / "sqlite_schema.sql"
        with self.app.app_context():
            init_sqlite_db(schema_path)
            seed_sample_data()
        self.client = self.app.test_client()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def _login(self, email: str, password: str) -> str:
        res = self.client.post("/api/auth/login", json={"email": email, "password": password})
        self.assertEqual(res.status_code, 200, res.get_json())
        return res.get_json()["token"]

    def _auth_header(self, token: str) -> dict:
        return {"Authorization": f"Bearer {token}"}

    def test_health_and_auth_flow(self):
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        self.assertEqual(health.get_json()["status"], "ok")
        self.assertFalse(health.get_json()["ml_model_available"])

        # Register new citizen
        reg = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Samir Rao",
                "email": "samir@example.com",
                "password": "Password123!",
            },
        )
        self.assertEqual(reg.status_code, 201)
        data = reg.get_json()
        self.assertEqual(data["user"]["role"], "citizen")

        # Duplicate email rejected
        dup = self.client.post(
            "/api/auth/register",
            json={
                "full_name": "Samir Rao",
                "email": "samir@example.com",
                "password": "Password123!",
            },
        )
        self.assertEqual(dup.status_code, 409)

        # Bad password rejected
        bad = self.client.post(
            "/api/auth/login",
            json={"email": "citizen@ecotrack.local", "password": "wrong-password"},
        )
        self.assertEqual(bad.status_code, 401)

    def test_rbac_enforcement(self):
        citizen_token = self._login("citizen@ecotrack.local", "Citizen@123")
        staff_token = self._login("staff@ecotrack.local", "Staff@123")
        admin_token = self._login("admin@ecotrack.local", "Admin@123")

        # Unauthenticated blocked
        self.assertEqual(self.client.get("/api/dashboard/summary").status_code, 401)

        # Citizen blocked from staff & admin endpoints
        self.assertEqual(
            self.client.get("/api/collections", headers=self._auth_header(citizen_token)).status_code,
            403,
        )
        self.assertEqual(
            self.client.get("/api/admin/users", headers=self._auth_header(citizen_token)).status_code,
            403,
        )

        # Staff allowed collections, blocked from admin
        self.assertEqual(
            self.client.get("/api/collections", headers=self._auth_header(staff_token)).status_code,
            200,
        )
        self.assertEqual(
            self.client.get("/api/admin/analytics", headers=self._auth_header(staff_token)).status_code,
            403,
        )

        # Admin allowed analytics
        self.assertEqual(
            self.client.get("/api/admin/analytics", headers=self._auth_header(admin_token)).status_code,
            200,
        )

    def test_report_submission_upload_validation_and_manual_review(self):
        citizen_token = self._login("citizen@ecotrack.local", "Citizen@123")
        staff_token = self._login("staff@ecotrack.local", "Staff@123")

        # Reject invalid disguised upload
        bad_upload = self.client.post(
            "/api/reports",
            headers=self._auth_header(citizen_token),
            data={
                "location": "Pine Street Corner",
                "overflow_level": "high",
                "image": (io.BytesIO(b"not-a-real-image"), "fake.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(bad_upload.status_code, 400)

        # Submit valid report with real PNG at repeated location ("Oak Street Market")
        res = self.client.post(
            "/api/reports",
            headers=self._auth_header(citizen_token),
            data={
                "location": "Oak Street Market",
                "overflow_percentage": "85",
                "description": "Bottles overflowing by south kiosk",
                "image": (_make_png_bytes(), "waste.png"),
            },
            content_type="multipart/form-data",
        )
        self.assertEqual(res.status_code, 201, res.get_json())
        body = res.get_json()
        report = body["report"]
        self.assertEqual(report["waste_category"], "Pending Review")
        self.assertEqual(report["needs_manual_review"], 1)
        self.assertFalse(body["classification"]["model_available"])
        # 85 * 0.50 = 42.5 + 3 repeats (20.0) = 62.5 (medium)
        self.assertGreaterEqual(report["priority_score"], 62.0)

        # Uploaded image is safely served
        img_res = self.client.get(report["image_url"])
        self.assertEqual(img_res.status_code, 200)
        img_res.close()

        # Staff manually reviews and assigns category Plastic
        rev = self.client.post(
            f"/api/reports/{report['id']}/review",
            headers=self._auth_header(staff_token),
            json={"category": "Plastic", "notes": "Confirmed PET bottles"},
        )
        self.assertEqual(rev.status_code, 200)
        self.assertEqual(rev.get_json()["report"]["waste_category"], "Plastic")
        self.assertEqual(rev.get_json()["report"]["needs_manual_review"], 0)

        # Staff updates collection status and logs note
        col = self.client.patch(
            f"/api/collections/{report['id']}/status",
            headers=self._auth_header(staff_token),
            json={"new_status": "collected", "notes": "Cleared by afternoon truck"},
        )
        self.assertEqual(col.status_code, 200)
        self.assertEqual(col.get_json()["report"]["status"], "collected")
        self.assertEqual(len(col.get_json()["collection_logs"]), 1)

    def test_standalone_classify_dashboard_and_admin_flows(self):
        admin_token = self._login("admin@ecotrack.local", "Admin@123")

        # Standalone classify endpoint
        cls_res = self.client.post(
            "/api/classify",
            headers=self._auth_header(admin_token),
            data={"image": (_make_png_bytes(), "test.png")},
            content_type="multipart/form-data",
        )
        self.assertEqual(cls_res.status_code, 200)
        self.assertFalse(cls_res.get_json()["model_available"])
        self.assertTrue(cls_res.get_json()["needs_manual_review"])

        # Dashboard summary
        dash = self.client.get("/api/dashboard/summary", headers=self._auth_header(admin_token))
        self.assertEqual(dash.status_code, 200)
        dash_data = dash.get_json()
        self.assertEqual(dash_data["kpis"]["total_reports"], 7)
        self.assertEqual(len(dash_data["weekly_trends"]), 7)
        self.assertGreaterEqual(len(dash_data["category_distribution"]), 5)

        # Admin user management: self-demotion prevented
        users_res = self.client.get("/api/admin/users", headers=self._auth_header(admin_token))
        self.assertEqual(users_res.status_code, 200)
        users = users_res.get_json()["users"]
        admin_user = next(u for u in users if u["email"] == "admin@ecotrack.local")
        citizen_user = next(u for u in users if u["email"] == "citizen@ecotrack.local")

        self_demote = self.client.patch(
            f"/api/admin/users/{admin_user['id']}",
            headers=self._auth_header(admin_token),
            json={"role": "citizen"},
        )
        self.assertEqual(self_demote.status_code, 400)

        # Promote citizen to staff
        promote = self.client.patch(
            f"/api/admin/users/{citizen_user['id']}",
            headers=self._auth_header(admin_token),
            json={"role": "staff", "is_active": True},
        )
        self.assertEqual(promote.status_code, 200)
        self.assertEqual(promote.get_json()["user"]["role"], "staff")

        # Admin analytics
        analytics = self.client.get("/api/admin/analytics", headers=self._auth_header(admin_token))
        self.assertEqual(analytics.status_code, 200)
        an_data = analytics.get_json()
        self.assertGreaterEqual(len(an_data["location_reports"]), 4)
        self.assertGreaterEqual(len(an_data["collection_performance"]), 2)


if __name__ == "__main__":
    unittest.main()
