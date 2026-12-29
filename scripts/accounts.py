"""Server-side user accounts. Only the opaque session identifier leaves the server."""
from contextlib import contextmanager
from hashlib import scrypt, sha256
import os
import re
import secrets
import sqlite3
import threading
import time

from fastapi import HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

DB = os.getenv("ZHIWEI_ACCOUNTS_DB")
COOKIE = "__Host-zhiwei"
PREFIX = "/api/v1/auth/"
PUBLIC = {PREFIX + name for name in ("session", "login", "register", "logout")}
TTL = 7 * 86400
workers = threading.BoundedSemaphore(2)


@contextmanager
def connection():
    db = sqlite3.connect(DB, timeout=5)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        with db:
            yield db
    finally:
        db.close()


def initialize():
    with connection() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users(
                account TEXT PRIMARY KEY, username TEXT NOT NULL,
                salt BLOB NOT NULL, password_hash BLOB NOT NULL, created INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sessions(
                digest BLOB PRIMARY KEY, account TEXT NOT NULL REFERENCES users(account) ON DELETE CASCADE,
                expires INTEGER NOT NULL
            );
            CREATE INDEX IF NOT EXISTS session_expiry ON sessions(expires);
        """)


def password_hash(password, salt):
    if not workers.acquire(blocking=False):
        raise HTTPException(429, "登录请求较多，请稍后再试。")
    try:
        return scrypt(password.encode(), salt=salt, n=2**15, r=8, p=3, dklen=32, maxmem=64*1024**2)
    finally:
        workers.release()


def fingerprint(token):
    return sha256(token.encode()).digest()


def find_user(token):
    if not token or not re.fullmatch(r"[A-Za-z0-9_-]{43}", token):
        return None
    with connection() as db:
        row = db.execute("""SELECT u.account, u.username FROM users u
            JOIN sessions s USING(account) WHERE s.digest=? AND s.expires>?""",
            (fingerprint(token), int(time.time()))).fetchone()
    return dict(account=row[0], username=row[1]) if row else None


def issue(db, account, ttl=TTL):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires<=?", (now,))
    db.execute("INSERT INTO sessions VALUES(?,?,?)", (fingerprint(token), account, now+ttl))
    return token


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    account: str
    password: str


class Registration(Credentials):
    username: str


def authenticate(body, request, response):
    account = body.account.strip().lower()
    if not re.fullmatch(r"[a-z0-9_]{3,32}", account):
        raise HTTPException(400, "账号需为 3–32 位英文字母、数字或下划线。")
    if not 8 <= len(body.password) <= 128 or not body.password.strip():
        raise HTTPException(400, "密码需为 8–128 位，不能全为空格。")
    with connection() as db:
        if isinstance(body, Registration):
            name = body.username.strip()
            if not 1 <= len(name) <= 24 or not name.isprintable():
                raise HTTPException(400, "请输入 1–24 个可显示字符作为用户名。")
            salt = secrets.token_bytes(16)
            hashed = password_hash(body.password, salt)
            try:
                db.execute("INSERT INTO users VALUES(?,?,?,?,?)",
                           (account, name, salt, hashed, int(time.time())))
            except sqlite3.IntegrityError:
                raise HTTPException(409, "这个账号已被注册，请换一个或直接登录。")
        else:
            row = db.execute("SELECT username,salt,password_hash FROM users WHERE account=?",
                             (account,)).fetchone()
            name, salt, expected = row or ("", bytes(16), bytes(32))
            if not secrets.compare_digest(password_hash(body.password, salt), expected) or not row:
                raise HTTPException(401, "账号或密码不正确，请重新输入。")
        db.execute("DELETE FROM sessions WHERE digest=?", (fingerprint(request.cookies.get(COOKIE, "")),))
        token = issue(db, account)
    response.set_cookie(COOKIE, token, max_age=TTL, secure=True, httponly=True, samesite="strict")
    return {"user": {"account": account, "username": name}}


async def protect(request):
    if not DB or request.url.path in PUBLIC:
        return
    user = await run_in_threadpool(find_user, request.cookies.get(COOKIE))
    if not user:
        return JSONResponse({"detail": "请登录后使用检测服务。"}, 401,
                            headers={"Cache-Control": "no-store"})
    request.state.user = user


def install(app):
    @app.get(PREFIX+"session")
    def session(request: Request):
        return {"enabled": bool(DB), "user": find_user(request.cookies.get(COOKIE)) if DB else None}

    if not DB:
        return
    initialize()

    @app.get(PREFIX+"guard", status_code=204)
    def guard():
        return Response(status_code=204)

    @app.post(PREFIX+"register", status_code=201)
    def register(body: Registration, request: Request, response: Response):
        return authenticate(body, request, response)

    @app.post(PREFIX+"login")
    def login(body: Credentials, request: Request, response: Response):
        return authenticate(body, request, response)

    @app.post(PREFIX+"logout")
    def logout(request: Request, response: Response):
        with connection() as db:
            db.execute("DELETE FROM sessions WHERE digest=?",
                       (fingerprint(request.cookies.get(COOKIE, "")),))
        response.delete_cookie(COOKIE, secure=True, httponly=True, samesite="strict")
        return {"user": None}
