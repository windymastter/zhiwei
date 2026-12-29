"""Check the active revision and run a dual inference before accepting a release."""
import json
import os
import time
import urllib.request

base = "http://172.18.0.2:8765"
host = os.environ["ZHIWEI_PUBLIC_HOST"]
revision = os.environ["ZHIWEI_REVISION"]


def request(path, body=None):
    headers = {"Host": host, "Content-Type": "application/json"}
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body else None, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as response:
        raw = response.read()
        return json.loads(raw) if path != "/" else raw


for i in range(45):
    try:
        status = request("/api/status")
        if status["revision"] == revision:
            break
    except (OSError, ValueError, KeyError):
        pass
    time.sleep(2)
else:
    raise SystemExit("API startup or revision check failed")
assert len(status["models"]) == 11
assert b'id="app"' in request("/")
assert request("/api/v1/capabilities")["location"] == "server"
sample = {"text": "今天下午三点在图书馆门口集合，记得带上学生证。"}
assert request("/api/v1/mail/analyze", sample)["level"] == "quiet"
result = request("/api/analyze", sample)
assert set(result["summary"]) == {"ai", "rumor"}
assert all(0 <= x["score"] <= 1 for x in result["summary"].values())
print("Ready:", revision, result["device"])
