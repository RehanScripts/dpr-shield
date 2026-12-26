"""Sign-in with scrypt password hashes and short-lived tokens."""
from __future__ import annotations

import hashlib
import hmac
import os
import time

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from . import db
from .config import settings

ROLES = ("viewer", "reviewer", "admin")
DEMO = [("admin@demo.local", "Demo Admin", "admin", "admin123"),
        ("reviewer@demo.local", "Demo Reviewer", "reviewer", "review123"),
        ("viewer@demo.local", "Demo Viewer", "viewer", "view123")]
_failures: dict[str, list[float]] = {}


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    return salt.hex() + ":" + hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=1).hex()


def _check(password: str, stored: str) -> bool:
    salt, digest = stored.split(":")
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex(), digest)


_DUMMY = hash_password("no such user")


def seed() -> None:
    if settings.demo_users and not db.one("SELECT id FROM users LIMIT 1"):
        for email, name, role, password in DEMO:
            db.run("INSERT INTO users(email,name,role,password) VALUES(?,?,?,?)", email, name, role, hash_password(password))


def login(email: str, password: str) -> dict:
    key = email.strip().lower()
    recent = [t for t in _failures.get(key, []) if time.time() - t < 300]
    if len(recent) >= 8:
        raise HTTPException(429, "Too many failed attempts. Try again in five minutes.")
    user = db.one("SELECT * FROM users WHERE email=?", key)
    if not _check(password, user["password"] if user else _DUMMY) or not user:
        _failures[key] = recent + [time.time()]
        raise HTTPException(401, "The email or password is wrong.")
    _failures.pop(key, None)
    token = jwt.encode({"sub": user["email"], "exp": int(time.time()) + settings.token_hours * 3600}, settings.secret(), algorithm="HS256")
    return {"token": token, "user": {k: user[k] for k in ("email", "name", "role")}}


_bearer = HTTPBearer(auto_error=False)


def current(cred: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    try:
        email = jwt.decode(cred.credentials, settings.secret(), algorithms=["HS256"])["sub"] if cred else None
    except jwt.PyJWTError:
        email = None
    user = db.one("SELECT email,name,role FROM users WHERE email=?", email) if email else None
    if not user:
        raise HTTPException(401, "Sign in to continue.")
    return user


def need(role: str):
    def check(user: dict = Depends(current)) -> dict:
        if ROLES.index(user["role"]) < ROLES.index(role):
            raise HTTPException(403, f"This needs the {role} role.")
        return user
    return check
