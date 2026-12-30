"""Check the active revision and run a dual inference before accepting a release."""
import json
import os
import secrets
import subprocess
import time
import urllib.error
import urllib.request

base = "http://172.18.0.2:8765"
host = os.environ["ZHIWEI_PUBLIC_HOST"]
revision = os.environ["ZHIWEI_REVISION"]
cookie = ""


def request(path, body=None):
    global cookie
    headers = {"Host": host, "Content-Type": "application/json"}
    if cookie:
        headers["Cookie"] = cookie
    req = urllib.request.Request(base + path, data=json.dumps(body).encode() if body is not None else None, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as response:
        if response.headers.get("Set-Cookie"):
            cookie = response.headers["Set-Cookie"].split(";", 1)[0]
        raw = response.read()
        return json.loads(raw) if path != "/" else raw


for i in range(45):
    try:
        if request("/api/v1/auth/session") == {"user": None, "enabled": True}:
            break
    except (OSError, ValueError, KeyError):
        pass
    time.sleep(2)
else:
    raise SystemExit("API startup or revision check failed")
assert b'id="app"' in request("/")
try:
    request("/api/status")
except urllib.error.HTTPError as exc:
    assert exc.code == 401
else:
    raise SystemExit("Missing login protection")

# Test the actual registration and login path without permanent test credentials.
account = "probe_" + secrets.token_hex(12)
credentials = dict(account=account, password=secrets.token_urlsafe(24))
request("/api/v1/auth/register", dict(**credentials, username="发布检查"))
try:
    request("/api/v1/auth/logout", {})
    request("/api/v1/auth/login", credentials)
    status = request("/api/status")
    assert status["revision"] == revision
    assert len([m for m in status["models"] if m["id"].endswith("-42")]) == 11
    assert sorted(m["task"] for m in status["models"] if m["default"]) == ["ai","rumor"]
    assert not any(m["id"].startswith("rumor-") and m["id"].endswith("-v2") for m in status["models"])
    capabilities=request("/api/v1/capabilities")
    assert capabilities["location"] == "server"
    if capabilities.get("news"):
        evidence=request("/api/v1/news/check",{"text":"2021年11月河南南阳市将迎来最强寒潮，最低气温降幅超10℃"})
        assert evidence["status"]=="support" and evidence["risk"]["kind"]=="news"
        assert evidence["entries"]>=7000 and evidence["items"][0]["exact"]
        print("Indexed records:",evidence["entries"],"fresh sources:",evidence["sources"])
    sample = {"text": "今天下午三点在图书馆门口集合，记得带上学生证。"}
    assert request("/api/v1/mail/analyze", sample)["level"] == "quiet"
    result = request("/api/analyze", sample)
    assert set(result["summary"]) == {"ai", "rumor"}
    assert all(0 <= x["score"] <= 1 for x in result["summary"].values())
    request("/api/v1/auth/logout", {})
finally:
    subprocess.run(["docker", "compose", "-f", "compose.yaml", "exec", "-T", "api",
                    "python", "-c", """import sys
sys.path.insert(0, "scripts")
import accounts
with accounts.connection() as db:
    db.execute("DELETE FROM users WHERE account=? AND username='发布检查'", (sys.argv[1],))
""", account], check=True, timeout=20)
print("Ready:", revision, result["device"])
