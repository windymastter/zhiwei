"""Account and session checks with an isolated production-style database."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from fastapi import FastAPI
from fastapi.testclient import TestClient
import access
import accounts


class Accounts(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for obj, name, value in ((accounts, "DB", str(Path(temp.name)/"users.sqlite3")),
                                 (access, "HOST", "testserver"),
                                 (access, "ORIGINS", {"https://testserver"})):
            change = patch.object(obj, name, value)
            change.start()
            self.addCleanup(change.stop)
        self.c = self.new_client()
        self.profile = dict(account="A_user", username="新用户", password="Example pass 123")
        self.credentials = dict(account="a_user", password=self.profile["password"])

    def new_client(self):
        app = FastAPI()
        access.install(app)
        c = TestClient(app, base_url="https://testserver")
        self.addCleanup(c.close)
        return c

    def auth(self, action, **body):
        return self.c.post(accounts.PREFIX+action, json=body)

    def test_session(self):
        self.assertEqual(self.c.get(accounts.PREFIX+"session").json(), dict(enabled=True,user=None))
        self.assertEqual(self.c.get("/api/status").status_code, 401)
        result = self.auth("register", **self.profile)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json()["user"], {"account":"a_user","username":"新用户"})
        for prop in ("Secure","HttpOnly","SameSite=strict","Path=/"):
            self.assertIn(prop,result.headers["set-cookie"])
        self.assertEqual(self.c.get(accounts.PREFIX+"guard").status_code, 204)
        token = self.c.cookies[accounts.COOKIE]
        with accounts.connection() as db:
            self.assertNotIn(self.profile["password"], str(db.execute("SELECT * FROM users").fetchall()))
            self.assertNotIn(token, str(db.execute("SELECT * FROM sessions").fetchall()))
        self.assertEqual(self.auth("register", **dict(self.profile,account="a_user")).status_code,409)
        self.assertEqual(self.auth("logout").status_code,200)
        self.assertIsNone(accounts.find_user(token))
        self.c = self.new_client()
        self.assertEqual(self.auth("login", **self.credentials).status_code,200)
        self.assertEqual(self.c.get(accounts.PREFIX+"session").json()["user"]["username"],"新用户")
        with accounts.connection() as db:
            db.execute("UPDATE sessions SET expires=1")
        self.assertEqual(self.c.get(accounts.PREFIX+"guard").status_code,401)

    def test_validation(self):
        for change in (dict(account="*xyz"),dict(password="短密码"),dict(username="  ")):
            self.assertEqual(self.auth("register", **dict(self.profile,**change)).status_code,400)
        invalid=self.auth("register", **self.credentials)
        self.assertEqual(invalid.status_code,422)
        self.assertNotIn(self.credentials["password"],invalid.text)
        self.assertEqual(self.c.post(accounts.PREFIX+"register",json=self.profile,
                                    headers={"Origin":"https://example.org"}).status_code,403)
        self.auth("register", **self.profile)
        self.auth("logout")
        self.assertEqual(self.auth("login", **dict(self.credentials,password="Wrong pass")).status_code,401)
        self.assertEqual(self.c.post("/api/v1/jobs",content=b"demo").status_code,401)


if __name__ == "__main__":
    unittest.main()
