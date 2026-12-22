"""Check that the reviewer login can read the four views and nothing private."""
import os
import unittest
from unittest.mock import patch

import psycopg

from app import app
from backend.maintenance import reviewer
from tests.test_library import create_user
from tests.test_quiz_options import payload


@unittest.skipUnless(os.getenv("TEST_DATABASE_URL"), "Set TEST_DATABASE_URL")
class ReviewerTest(unittest.TestCase):
    def test_reads_only_coded_views(self):
        owner = os.environ["TEST_DATABASE_URL"]
        setting = patch.dict(os.environ, DATABASE_URL=owner)
        setting.start()
        self.addCleanup(setting.stop)
        client = app.test_client()
        client.get("/api/profile")
        user = create_user(client)
        for path, data in (("matches", dict(answers=payload())), ("rate", dict(id="B0C4CG4NCZ", stars=4))):
            self.assertEqual(client.post("/api/" + path, json=data).status_code, 200)
        try:
            with psycopg.connect(owner) as db:
                url = reviewer(db, owner)
                self.assertIn("scentbook_reviewer:", url)
                self.assertIsNone(reviewer(db, owner))
            with psycopg.connect(url, autocommit=True) as db:
                for view in ("people", "quiz_answers", "ratings", "recommendations"):
                    rows = db.execute(f"select * from {view}")
                    names = {c.name for c in rows.description}
                    self.assertFalse(names & {"id", "email", "username", "password_hash", "gender", "age_range"})
                    text = str(rows.fetchall())
                    self.assertGreater(len(text), 2)
                    self.assertNotIn(user["username"], text)
                for table in ("public.profiles", "public.profile_sessions", "public.shelf",
                              "public.survey_responses", "review.person_codes"):
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        db.execute(f"select * from {table}")
                db.execute("set default_transaction_read_only = off")
                for write in ("delete from public.shelf", "delete from review.people", "create table review.x (a int)",
                              "create table public.x (a int)"):
                    with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                        db.execute(write)
                before = db.execute("select count(*) from people").fetchone()[0]
            self.assertEqual(client.post("/api/feedback-settings", json=dict(compare=False)).status_code, 200)
            with psycopg.connect(url) as db:
                self.assertEqual(db.execute("select count(*) from people").fetchone()[0], before - 1)
        finally:
            with psycopg.connect(owner) as db:
                db.execute("drop owned by scentbook_reviewer; drop role scentbook_reviewer; drop schema review cascade")


if __name__ == "__main__":
    unittest.main()
