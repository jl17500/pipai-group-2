import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import psycopg

from app import app
from backend.maintenance import cleanup
from tools.evaluation.cold_start_audit import scenarios


class HeaderTests(unittest.TestCase):
    def test_immutable_cache_only_for_existing_versioned_assets(self):
        client = app.test_client()
        self.addCleanup(setattr, app, "static_folder", app.static_folder)
        with TemporaryDirectory() as folder:
            app.static_folder = folder
            (Path(folder) / "assets").mkdir()
            for name in ("assets/index-Abc123_-.js", "assets/index.js", "discover.webp", "index.html"):
                (Path(folder) / name).write_bytes(b"test")
            for path in ("/", "/quiz", "/discover.webp", "/assets/index.js", "/assets/missing-12345678.js",
                         "/assets/index-Abc123_-.js"):
                with client.get(path) as response:
                    self.assertEqual(response.cache_control.immutable, path == "/assets/index-Abc123_-.js", path)

    def test_catalog_revalidates_each_encoding_separately(self):
        client = app.test_client()
        plain = client.get("/api/catalog?offers=4")
        zipped = client.get("/api/catalog?offers=4", headers={"Accept-Encoding": "gzip"})
        self.assertNotEqual(plain.headers["ETag"], zipped.headers["ETag"])
        for encoding, prior in (("identity", plain), ("gzip", zipped)):
            headers = {"Accept-Encoding": encoding, "If-None-Match": prior.headers["ETag"]}
            result = client.get("/api/catalog?offers=4", headers=headers)
            self.assertEqual(result.status_code, 304)
            self.assertFalse(result.data)

    def test_https(self):
        with patch.dict(app.config, PRODUCTION=True, RATE_LIMITS=False):
            client = app.test_client()
            self.assertEqual(client.get("/", headers={"X-Forwarded-Proto": "https"}).status_code, 403)
            response = client.get("/", base_url="https://localhost")
            self.addCleanup(response.close)
            self.assertIn("frame-ancestors 'none'", response.headers["Content-Security-Policy"])
            self.assertIn("max-age=", response.headers["Strict-Transport-Security"])
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Use disposable PostgreSQL")
class AccountTests(unittest.TestCase):
    def setUp(self):
        self.url = os.environ["TEST_DATABASE_URL"]
        self.enterContext(patch.dict(os.environ, DATABASE_URL=self.url))
        self.enterContext(patch.dict(app.config, PRODUCTION=True, RATE_LIMITS=False))
        self.client = app.test_client()
        self.name = uuid4().hex
        self.email = self.name+"@example.invalid"
        self.fields = dict(username=self.name, email=self.email, password=uuid4().hex)
        response = self.client.get("/api/profile", base_url="https://localhost")
        self.assertIn("Secure", response.headers["Set-Cookie"])
        self.assertIn("HttpOnly", response.headers["Set-Cookie"])

    def post(self, route, status=200, **data):
        response = self.client.post("/api/"+route, json=data, base_url="https://localhost")
        self.assertEqual(response.status_code, status, response.data)
        return response.json

    def test_account_lifecycle(self):
        self.post("matches", answers=next(scenarios()))
        self.assertIn("matches", self.post("register", **self.fields))
        with psycopg.connect(self.url) as db:
            uid, = db.execute("select id from profiles where email=%s", (self.email,)).fetchone()
        peer = app.test_client()
        self.assertEqual(peer.post("/api/login", base_url="https://localhost", json=self.fields).status_code, 200)
        self.post("logout-all")
        self.assertEqual(peer.post("/api/sharing", base_url="https://localhost", json={"public": True}).status_code, 401)
        self.post("login", **self.fields)
        self.post("delete-account", 400, password="wrong")
        self.post("delete-account", password=self.fields["password"])
        with psycopg.connect(self.url) as db:
            self.assertIsNone(db.execute("select id from profiles where id=%s", (uid,)).fetchone())
            self.assertIsNone(db.execute("select id from survey_responses where visitor_id=%s", (uid,)).fetchone())

    def test_limits_and_cleanup(self):
        address = "::"+self.name[:4]+":"+self.name[4:8]
        with patch.dict(app.config, RATE_LIMITS=True):
            for route in ("login", "register"):
                for i in range(11):
                    response = self.client.post("/api/"+route, json={}, base_url="https://localhost", environ_base={"REMOTE_ADDR": address})
                    self.assertEqual(response.status_code, 400 if i<10 else 429)
        with psycopg.connect(self.url) as db:
            db.execute("insert into profiles(id,created_at) values (%s,now()-interval '31 days')", (self.name,))
            db.execute("insert into profile_sessions values (%s,%s,now()-interval '1 day')", (self.name,self.name))
            cleanup(db)
            self.assertIsNone(db.execute("select id from profiles where id=%s", (self.name,)).fetchone())
            db.rollback()
