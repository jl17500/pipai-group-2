"""Check the live-site switch for sample accounts, using a web role that cannot create tables."""
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import psycopg
from psycopg import sql

from app import app
from backend.preview_profiles import PROFILES, enable, prepare
from tests.test_library import fresh_preview_schema


class SwitchTest(unittest.TestCase):
    def test_switch(self):
        code = "from app import app; print(len(app.config.get('PREVIEW_PROFILES', [])))"
        for value, count in ((None, "0"), ("0", "0"), ("1", "8")):
            env = {k: v for k, v in os.environ.items() if k != "SCENTBOOK_TEST_ACCOUNTS"}
            if value is not None:
                env["SCENTBOOK_TEST_ACCOUNTS"] = value
            out = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parents[1],
                                 env=env, capture_output=True, text=True, check=True)
            self.assertEqual(out.stdout.strip(), count)


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL")
class RestrictedRoleTest(unittest.TestCase):
    def test_web_role_can_use_accounts_it_cannot_create(self):
        owner = os.environ["TEST_DATABASE_URL"]
        role, password = "web_" + uuid4().hex, uuid4().hex
        parts = urlsplit(owner)
        host = parts.netloc.rsplit("@", 1)[-1]
        web = urlunsplit(parts._replace(netloc=f"{role}:{password}@{host}"))
        with psycopg.connect(owner) as db:
            db.execute(sql.SQL("create role {} login password {}").format(sql.Identifier(role), sql.Literal(password)))
        try:
            with patch.dict(app.config), patch.dict(os.environ, DATABASE_URL=web), fresh_preview_schema():
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    enable(app)
                before = self.count(owner)
                prepare(app, owner, role)
                prepare(app, owner, role)  # safe to repeat
                enable(app, create=False)
                client = app.test_client()
                for name in PROFILES:
                    profile = client.get("/api/profile", headers={"X-Test-Profile": name}).json
                    self.assertTrue(profile["isTest"])
                    self.assertEqual(len(profile["matches"]), 5)
                rated = client.post("/api/rate", headers={"X-Test-Profile": "maya"}, json=dict(id="B0C4CG4NCZ", stars=2))
                self.assertEqual(rated.status_code, 200, rated.data)
                quiz = client.post("/api/matches", headers={"X-Test-Profile": "maya"}, json={})
                self.assertEqual(quiz.status_code, 200, quiz.data)
                self.assertEqual(self.count(owner), before)
        finally:
            with psycopg.connect(owner) as db:
                db.execute(sql.SQL("drop role {}").format(sql.Identifier(role)))

    @staticmethod
    def count(url):
        with psycopg.connect(url) as db:
            return db.execute("select (select count(*) from public.profiles), (select count(*) from public.shelf)").fetchone()


if __name__ == "__main__":
    unittest.main()
