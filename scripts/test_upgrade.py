"""Quick local checks. Run with the project's Python from the project root."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import access
from workbench import app


class Upgrade(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        change = patch.object(access, "FILE", Path(self.tmp.name) / "pair.json")
        change.start()
        self.addCleanup(change.stop)
        self.c = TestClient(app)
        self.addCleanup(self.c.close)

    def test_web(self):
        self.assertEqual(len(self.c.get("/api/status").json()["models"]), 11)
        self.assertEqual(self.c.get("/api/v1/capabilities").json()["location"], "local")
        self.assertEqual(self.c.post("/api/analyze",json={"text":"短"}).status_code,422)
        self.assertEqual(self.c.post("/api/analyze",json={},headers={"Origin":"https://unrelated.invalid"}).status_code,403)
        self.assertEqual(self.c.post("/api/analyze",content="{}").status_code,415)

    def test_pair(self):
        headers = {"x-zhiwei-extension":"a"*32,"Origin":"chrome-extension://"+"a"*32}
        url="/api/v1/mail/analyze"
        body={"text":"今天下午部门会议改在三点召开。"}
        self.assertEqual(self.c.post(url,json=body,headers=headers).status_code,403)
        self.assertEqual(self.c.post("/api/v1/pair/code",json={},headers=headers).status_code,403)
        code=self.c.post("/api/v1/pair/code",json={}).json()
        response=self.c.post("/api/v1/pair",json=code,headers=headers)
        headers["x-zhiwei-token"]=response.json()["token"]
        self.assertEqual(self.c.post("/api/v1/pair",json=code,headers=headers).status_code,403)
        self.assertEqual(self.c.post(url,json=body,headers=headers).status_code,200)
        self.assertEqual(self.c.delete("/api/v1/pair").status_code,200)
        self.assertEqual(self.c.post(url,json=body,headers=headers).status_code,403)

    def test_mail(self):
        def screen(text, **extra):
            return self.c.post("/api/v1/mail/analyze",json=dict(text=text,**extra)).json()
        a=screen("请在两小时内重新验证账户。",links=[{"label":"bank.example","href":"https://unrelated.invalid/#x"}])
        self.assertEqual(a["level"],"high")
        self.assertIn("mismatch",[e["key"] for e in a["evidence"]])
        self.assertEqual(screen("您的限时优惠券已到账。点击这里退订。")["marketing"],"疑似营销")
        self.assertEqual(screen("银行不会要求您提供验证码，请勿转账。")["level"],"quiet")
        self.assertIn("按钮真实目标",screen("请查看今天的课程安排。")["unchecked"])
        self.assertEqual(screen("Hello")["level"],"unknown")
        self.assertEqual(screen("请查看会议安排",links=[{"label":"x","href":"http://["}])["domains"],[])


if __name__ == "__main__":
    unittest.main(verbosity=2)
