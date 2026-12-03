import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Grant, SessionToken, User, db_session


def password_hash(password):
    salt = secrets.token_bytes(16)
    return (
        salt.hex()
        + "."
        + hashlib.scrypt(password.encode(), salt=salt, n=2**15, r=8, p=1, maxmem=64 * 1024**2).hex()
    )


def verify(password, digest):
    salt, key = digest.split(".")
    test = hashlib.scrypt(
        password.encode(), salt=bytes.fromhex(salt), n=2**15, r=8, p=1, maxmem=64 * 1024**2
    )
    return hmac.compare_digest(test, bytes.fromhex(key))


def hashed(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current(request: Request, db: Session = Depends(db_session)):
    token = db.get(SessionToken, hashed(request.cookies.get("comply_session", "")))
    user = db.get(User, token.user) if token and token.expires > time.time() else None
    if not user or not user.active:
        raise HTTPException(401, "Sign in to continue.")
    return user


def permits(db, user):
    return list(db.scalars(select(Grant.permission).where(Grant.role == user.role)))


def need(permission):
    def check(user: User = Depends(current), db: Session = Depends(db_session)):
        if permission not in permits(db, user):
            raise HTTPException(403, "Your role cannot perform this action.")
        return user

    return check


attempts = defaultdict(deque)
lock = Lock()


def limit(key, count=15):
    with lock:
        times = attempts[key]
        while times and times[0] < time.monotonic() - 60:
            times.popleft()
        if len(times) >= count:
            raise HTTPException(429, "Too many attempts. Try again in one minute.")
        times.append(time.monotonic())
