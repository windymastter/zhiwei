"""Same-origin web client and explicit, revocable local extension pairing."""
import hashlib
import json
import os
import re
import secrets
import threading
import time
import accounts
from pathlib import Path

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

HOST = os.getenv("ZHIWEI_PUBLIC_HOST", "").lower()
ORIGINS = {"https://" + HOST} if HOST else {
    f"http://{host}:{port}" for host in ("127.0.0.1", "localhost") for port in (8765, 5173)
}
FILE = Path(__file__).resolve().parents[1] / ".work/extension.json"
lock = threading.Lock()
pair = {}
extension = re.compile(r"[a-p]{32}")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def stored():
    try:
        return json.loads(FILE.read_text(encoding="utf8"))
    except (OSError, ValueError):
        return {}


class Pair(BaseModel):
    code: str = Field(pattern=r"^[0-9]{8}$")


def install(app):
    accounts.install(app)
    @app.middleware("http")
    async def protect(request: Request, call_next):
        path = request.url.path
        if not path.startswith("/api/"):
            response = await call_next(request)
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["X-Content-Type-Options"] = "nosniff"
            response.headers["Referrer-Policy"] = "no-referrer"
            return response
        headers = request.headers
        origin = headers.get("origin", "")
        plugin = headers.get("x-zhiwei-extension", "")
        if plugin or origin.startswith("chrome-extension://"):
            allowed = (not HOST and extension.fullmatch(plugin)
                       and origin in ("", "chrome-extension://" + plugin)
                       and path in ("/api/analyze", "/api/v1/mail/analyze", "/api/v1/pair"))
            if allowed and path != "/api/v1/pair":
                auth = stored()
                allowed = (plugin == auth.get("id") and
                           secrets.compare_digest(digest(headers.get("x-zhiwei-token", "")), auth.get("hash", "")))
            if not allowed:
                return JSONResponse({"detail": "请先在知微工作台配对扩展。"}, 403)
        elif (origin and origin not in ORIGINS) or headers.get("sec-fetch-site") == "cross-site":
            return JSONResponse({"detail": "不允许跨站访问。"}, 403)
        denied = await accounts.protect(request)
        if denied is not None:
            return denied
        if request.method == "POST":
            media = path == "/api/v1/jobs"
            limit = (100 if headers.get("x-media-kind") == "video" else 10)*1024**2 if media else 256*1024
            length = headers.get("content-length", "")
            if not length.isdigit() or len(length)>10 or int(length)>limit:
                return JSONResponse({"detail": "请求过大或未指定大小。"}, 413)
            if not media and headers.get("content-type", "").split(";")[0].strip() != "application/json":
                return JSONResponse({"detail": "仅接收 JSON。"}, 415)
        response = await call_next(request)
        if path.startswith(accounts.PREFIX) and response.status_code == 422:
            # Do not reflect submitted credentials in framework validation errors.
            response = JSONResponse({"detail": "请检查账号、用户名和密码格式。"}, 422)
        response.headers["Cache-Control"] = "no-store"
        return response

    if HOST:
        return

    @app.post("/api/v1/pair/code")
    def code():
        with lock:
            value = f"{secrets.randbelow(100000000):08d}"
            pair.update(code=value, until=time.monotonic()+120, remaining=5)
            return {"code": value}

    @app.post("/api/v1/pair")
    def connect(body: Pair, request: Request):
        plugin = request.headers.get("x-zhiwei-extension", "")
        if not extension.fullmatch(plugin):
            raise HTTPException(403, "请从扩展发起配对。")
        with lock:
            if pair.get("until", 0) < time.monotonic() or pair["remaining"] <= 0:
                raise HTTPException(403, "配对码已过期，请重新生成。")
            pair["remaining"] -= 1
            if not secrets.compare_digest(body.code, pair["code"]):
                raise HTTPException(403, "配对码不正确。")
            token = secrets.token_urlsafe(32)
            pair.clear()
            FILE.parent.mkdir(exist_ok=True)
            FILE.write_text(json.dumps({"id": plugin, "hash": digest(token)}), encoding="utf8")
            return {"token": token}

    @app.delete("/api/v1/pair")
    def revoke():
        with lock:
            pair.clear()
            FILE.unlink(missing_ok=True)
        return {"revoked": True}
