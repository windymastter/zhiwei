"""GitHub hosted runner only. No deploy keys or long-lived registry credentials."""
import base64
import json
import os
import re
import urllib.parse
import urllib.request

env = os.environ
host = env['TARGET']
digest = env['DIGEST']
repo = "windymastter/zhiwei"
assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest)
assert re.fullmatch(r"[A-Za-z0-9.-]+", host)
print("::add-mask::" + host)


def get(url, auth):
    request = urllib.request.Request(url, headers={"Authorization": auth})
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.load(response)


basic = base64.b64encode((env['GITHUB_ACTOR'] + ":" + env['GH_TOKEN']).encode()).decode()
query = urllib.parse.urlencode({"service":"ghcr.io","scope":f"repository:{repo}:pull"})
token = get("https://ghcr.io/token?" + query, "Basic " + basic)["token"]
print("::add-mask::" + token)
audience = "zhiwei-release-" + digest
identity = get(env["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=" + urllib.parse.quote(audience),
               "Bearer " + env["ACTIONS_ID_TOKEN_REQUEST_TOKEN"])["value"]
print("::add-mask::" + identity)
payload = json.dumps(dict(identity=identity,digest=digest,registry=token)).encode()
request = urllib.request.Request("https://"+host+"/_release", data=payload,
                                 headers={"Content-Type":"application/json"})
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


opener = urllib.request.build_opener(NoRedirect)
with opener.open(request, timeout=1500) as response:
    status = json.load(response)
    if status.get("revision") != env["GITHUB_SHA"]:
        raise SystemExit("Unexpected revision")
print("Production healthy", status["revision"])
