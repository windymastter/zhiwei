"""Quick local checks. Run with the project's Python from the project root."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
import access
import workbench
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
        models=self.c.get("/api/status").json()["models"]
        self.assertEqual(len([m for m in models if m["id"].endswith("-42")]), 11)
        self.assertEqual(sorted(m["task"] for m in models if m["default"]), ["ai","rumor"])
        self.assertEqual(self.c.get("/api/v1/capabilities").json()["location"], "local")
        self.assertEqual(self.c.post("/api/analyze",json={"text":"短"}).status_code,422)
        self.assertEqual(self.c.post("/api/analyze",json={},headers={"Origin":"https://unrelated.invalid"}).status_code,403)
        self.assertEqual(self.c.post("/api/analyze",content="{}").status_code,415)

    def test_portable_inference(self):
        if not workbench.PORTABLE:
            self.skipTest("Run with ZHIWEI_PORTABLE=1 for the source distribution")
        models=self.c.get("/api/status").json()["models"]
        self.assertEqual({m['id'] for m in models if m['available']},set(workbench.portable_svm.NAMES))
        sample="明天下午图书馆举行读书会，请同学们提前登记。"
        result=self.c.post("/api/analyze",json={"text":sample}).json()
        self.assertEqual(result['device'],'CPU')
        self.assertEqual(set(result['summary']),{'ai','rumor'})
        self.assertEqual(''.join(t['text'] for t in result['tokens']),sample)
        for m in models:
            r=self.c.post("/api/compare",json={"text":sample,"model":m['id']})
            self.assertEqual(r.status_code,200 if m['available'] else 409)
            if m['default']:
                self.assertAlmostEqual(r.json()['score'],result['summary'][m['task']]['score'])
        self.assertNotIn('torch',__import__('sys').modules)

    def test_inference_limits_and_cache(self):
        sample="第一句消息较长。第二句，第三句。第四部分，也请核实。第五部分有变化。"
        calls=[]
        def predict(rows):
            calls.extend(rows)
            return [len(t)/100 for t in rows]
        with patch.object(workbench,'COMPACT',True), patch.object(workbench,'_margins',workbench.OrderedDict()):
            short=workbench.candidates([sample]*8,'auto')
            self.assertEqual(len(short),16)
            self.assertEqual(len({a for a,b,c in short}),8)
            self.assertGreater(len(workbench.candidates([sample]*8,'full')),16)
            self.assertEqual(workbench.candidates([sample],'off'),[])
            for scope,model in [('A','ai'),('A','ai'),('B','ai'),('B','rumor')]:
                scores=workbench.scored(predict,[sample,sample],model,scope)
                self.assertEqual(scores,[workbench.sigmoid(len(sample)/100)]*2)
            self.assertEqual(len(calls),3)
            self.assertNotIn(sample,str(workbench._margins))
            with patch.object(workbench.time,'monotonic',return_value=workbench.time.monotonic()+91):
                workbench.scored(predict,[sample],'ai','A')
                self.assertEqual(len(calls),4)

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
