"""
Security tests. Run from the backend folder:

    python -m unittest discover -s tests -v

Uses a temporary data folder and config, never the real ones.
"""
import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

_temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
TEMP_DIR = Path(_temp.name)
CONFIG_PATH = TEMP_DIR / "config.json"
PASSWORD = "correct horse battery"

os.environ["LISTABOB_DATA_DIR"] = str(TEMP_DIR / "data")
os.environ["LISTABOB_CONFIG_PATH"] = str(CONFIG_PATH)


def write_legacy_config():
    CONFIG_PATH.write_text(json.dumps({
        "password": PASSWORD,
        "revoke_timestamp": "2026-01-01T00:00:00Z",
        "backup_path": str(TEMP_DIR / "backups"),
        "port": 8654,
        "gemini_api_key": "old-key",
    }))


write_legacy_config()

from fastapi.testclient import TestClient  # noqa: E402

from app import config_store, main  # noqa: E402
from app.api.auth import login_limiter  # noqa: E402
from app.database import SessionLocal, engine  # noqa: E402
from app.models import AuthSession  # noqa: E402

PUBLIC = {
    ("GET", "/api/health"),
    ("POST", "/api/auth/login"),
    ("POST", "/api/auth/logout"),
    ("GET", "/api/auth/session"),
}


def tearDownModule():
    engine.dispose()


class SecurityTestCase(unittest.TestCase):
    def setUp(self):
        write_legacy_config()
        login_limiter._attempts.clear()
        self.client = TestClient(main.app)

    def login(self, client=None):
        response = (client or self.client).post("/api/auth/login", json={"password": PASSWORD})
        self.assertEqual(response.status_code, 200)
        return response


class AccessTests(SecurityTestCase):
    def test_every_endpoint_rejects_anonymous_requests(self):
        checked = 0
        for path, operations in main.app.openapi()["paths"].items():
            for method in operations:
                if (method.upper(), path) in PUBLIC:
                    continue
                url = path.replace("{", "").replace("}", "")
                with self.subTest(method=method, path=path):
                    self.assertEqual(self.client.request(method, url).status_code, 401)
                checked += 1
        self.assertGreater(checked, 30)

    def test_invalid_tokens_are_rejected(self):
        for headers in ({"Authorization": "Bearer nope"}, {"Cookie": "listabob_session=nope"}):
            with self.subTest(headers=headers):
                self.assertEqual(self.client.get("/api/lists", headers=headers).status_code, 401)

    def test_cookie_works_for_web_app(self):
        cookie = self.login().headers["set-cookie"].lower()
        self.assertIn("httponly", cookie)
        self.assertIn("samesite=strict", cookie)
        self.assertEqual(self.client.get("/api/lists").status_code, 200)
        self.assertEqual(self.client.get("/api/auth/session").json(), {"authenticated": True})

    def test_cookie_is_secure_behind_https_proxy(self):
        response = self.client.post(
            "/api/auth/login", json={"password": PASSWORD}, headers={"X-Forwarded-Proto": "https"}
        )
        self.assertIn("secure", response.headers["set-cookie"].lower())

    def test_bearer_token_works_for_api_clients(self):
        token = self.login().json()["token"]
        api_client = TestClient(main.app)
        headers = {"Authorization": f"Bearer {token}"}
        self.assertEqual(api_client.get("/api/v1/lists", headers=headers).status_code, 200)

    def test_logout_ends_the_session(self):
        headers = {"Authorization": f"Bearer {self.login().json()['token']}"}
        self.assertEqual(self.client.post("/api/auth/logout").status_code, 204)
        self.assertEqual(TestClient(main.app).get("/api/lists", headers=headers).status_code, 401)

    def test_expired_session_is_rejected(self):
        self.login()
        with SessionLocal() as db:
            for session in db.query(AuthSession):
                session.expires_at = session.created_at
            db.commit()
        self.assertEqual(self.client.get("/api/lists").status_code, 401)

    def test_changing_revoke_timestamp_signs_everyone_out(self):
        self.login()
        config = json.loads(CONFIG_PATH.read_text())
        config["revoke_timestamp"] = "2030-01-01T00:00:00Z"
        CONFIG_PATH.write_text(json.dumps(config))
        self.assertEqual(self.client.get("/api/lists").status_code, 401)


class PasswordTests(SecurityTestCase):
    def test_legacy_config_is_upgraded(self):
        self.login()
        text = CONFIG_PATH.read_text()
        config = json.loads(text)
        self.assertNotIn(PASSWORD, text)
        self.assertNotIn("gemini_api_key", config)
        self.assertEqual(config["port"], 8654)

    def test_default_password_is_never_accepted(self):
        for config in ({"password": "listabob"}, {}):
            with self.subTest(config=config):
                CONFIG_PATH.write_text(json.dumps(config))
                response = self.client.post("/api/auth/login", json={"password": "listabob"})
                self.assertEqual(response.status_code, 401)
                generated = config_store.INITIAL_PASSWORD_PATH.read_text().strip()
                response = self.client.post("/api/auth/login", json={"password": generated})
                self.assertEqual(response.status_code, 200)

    def test_change_password(self):
        self.login()
        url = "/api/system/change-password"
        new = "a much better password"
        wrong = self.client.post(url, json={"current_password": "wrong", "new_password": new})
        self.assertEqual(wrong.status_code, 400)
        short = self.client.post(url, json={"current_password": PASSWORD, "new_password": "short"})
        self.assertEqual(short.status_code, 422)
        changed = self.client.post(url, json={"current_password": PASSWORD, "new_password": new})
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(self.client.get("/api/lists").status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={"password": PASSWORD}).status_code, 401)
        self.assertEqual(self.client.post("/api/auth/login", json={"password": new}).status_code, 200)

    def test_login_attempts_are_limited_per_client(self):
        proxied = TestClient(main.app, client=("127.0.0.1", 1234))

        def attempt(password, ip):
            return proxied.post(
                "/api/auth/login", json={"password": password}, headers={"CF-Connecting-IP": ip}
            ).status_code

        self.assertEqual([attempt("wrong", "203.0.113.1") for _ in range(6)], [401] * 5 + [429])
        self.assertEqual(attempt(PASSWORD, "203.0.113.1"), 429)
        self.assertEqual(attempt(PASSWORD, "203.0.113.2"), 200)

    def test_public_peer_cannot_spoof_its_address(self):
        direct = TestClient(main.app, client=("8.8.8.8", 1234))
        codes = [
            direct.post(
                "/api/auth/login", json={"password": "wrong"}, headers={"CF-Connecting-IP": f"203.0.113.{i}"}
            ).status_code
            for i in range(6)
        ]
        self.assertEqual(codes[-1], 429)


class FileTests(SecurityTestCase):
    def setUp(self):
        super().setUp()
        static = TEMP_DIR / "static"
        (static / "assets").mkdir(parents=True, exist_ok=True)
        (static / "index.html").write_text("INDEX")
        (static / "assets" / "app.js").write_text("ASSET")
        original = main.static_files
        main.static_files = main.index_static_files(static)
        self.addCleanup(setattr, main, "static_files", original)

    def test_static_files_and_app_routes_are_served(self):
        self.assertEqual(self.client.get("/").text, "INDEX")
        self.assertEqual(self.client.get("/list/abc").text, "INDEX")
        self.assertEqual(self.client.get("/assets/app.js").text, "ASSET")
        self.assertEqual(self.client.get("/assets/gone.js").status_code, 404)
        self.assertEqual(self.client.get("/api/nope").status_code, 404)

    def test_files_outside_static_folder_are_not_served(self):
        absolute = CONFIG_PATH.as_posix()
        for path in (
            "/..%2fconfig.json",
            "/..%5cconfig.json",
            "/%2e%2e/config.json",
            "/assets/..%2f..%2fconfig.json",
            f"/{absolute}",
            f"//{absolute.lstrip('/')}",
        ):
            with self.subTest(path=path):
                response = self.client.get(f"http://testserver{path}")
                self.assertNotIn("password", response.text)

    def test_docs_are_not_public(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).text, "INDEX")

    def test_backup_only_goes_to_configured_folder(self):
        self.login()
        elsewhere = TEMP_DIR / "elsewhere"
        self.client.put("/api/system/config", json={"backup_path": str(elsewhere)})
        response = self.client.post("/api/system/backup", json={"backup_path": str(elsewhere)})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(elsewhere.exists())
        self.assertEqual(Path(response.json()["backup_file"]).parent, TEMP_DIR / "backups")
        self.assertTrue(Path(response.json()["backup_file"]).exists())

    def test_backup_status(self):
        self.login()
        folder = TEMP_DIR / "status"
        folder.mkdir(exist_ok=True)

        def ago(**kwargs):
            return (datetime.now(timezone.utc) - timedelta(**kwargs)).isoformat()

        def status(content=None):
            if content is not None:
                text = content if isinstance(content, str) else json.dumps(content)
                (folder / "status.json").write_text(text)
            return self.client.get("/api/system/backup-status").json()

        self.assertEqual((status()["enabled"], status()["overdue"]), (False, False))
        with mock.patch.dict(os.environ, {"LISTABOB_BACKUP_DIR": str(folder)}):
            self.assertTrue(status()["overdue"], "missing file")
            self.assertTrue(status("{broken")["overdue"], "unreadable file")
            self.assertFalse(status({"last_backup": ago(hours=30), "last_upload": ago(hours=30)})["overdue"])
            self.assertTrue(status({"last_backup": ago(days=3), "last_upload": ago(days=3)})["overdue"])
            stuck = status({"last_backup": ago(hours=1), "last_upload": ago(days=3), "error": "offline"})
            self.assertEqual((stuck["overdue"], stuck["error"]), (True, "offline"))
            self.assertTrue(status({"last_backup": ago(hours=1)})["overdue"], "never uploaded")

    def test_backup_dir_environment_variable_wins(self):
        self.login()
        folder = TEMP_DIR / "env-backups"
        with mock.patch.dict(os.environ, {"LISTABOB_BACKUP_DIR": str(folder)}):
            response = self.client.post("/api/system/backup")
        self.assertEqual(Path(response.json()["backup_file"]).parent, folder)


if __name__ == "__main__":
    unittest.main()
