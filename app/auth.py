"""Local demonstration authentication. Replace with enterprise SSO before production use."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from typing import Annotated

from fastapi import Depends, Header, HTTPException

ROLES = {"reporter", "manager", "rectifier", "inspector", "leader"}
DEMO_USERS = (
    ("reporter", "巡检员", "reporter"), ("manager", "安全管理员", "manager"),
    ("rectifier", "整改负责人（演示）", "rectifier"), ("rectifier_1", "整改负责人 1 号", "rectifier"), ("rectifier_2", "整改负责人 2 号", "rectifier"),
    ("inspector", "复查人员（演示）", "inspector"), ("inspector_1", "复查人员 1 号", "inspector"), ("inspector_2", "复查人员 2 号", "inspector"),
    ("leader", "部门领导", "leader"),
)


def _auth_secret() -> bytes:
    secret = os.getenv("AUTH_SECRET", "")
    if len(secret) < 32:
        raise RuntimeError("AUTH_SECRET 未配置或长度不足；请在 .env 设置至少 32 位随机值")
    return secret.encode()


def password_hash(password: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), b"fireguard-demo-v1", 120_000).hex()


def issue_token(user: dict) -> str:
    raw = json.dumps({"id": user["id"], "exp": int(time.time()) + 8 * 3600}, separators=(",", ":")).encode()
    payload = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    signature = hmac.new(_auth_secret(), payload.encode(), hashlib.sha256).hexdigest()
    return f"{payload}.{signature}"


def _token_user_id(token: str) -> int:
    try:
        payload, signature = token.split(".", 1)
        if not hmac.compare_digest(signature, hmac.new(_auth_secret(), payload.encode(), hashlib.sha256).hexdigest()):
            raise ValueError
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
        if data["exp"] < time.time():
            raise ValueError
        return int(data["id"])
    except Exception as error:
        raise HTTPException(401, "登录已失效，请重新登录") from error


def current_user(authorization: Annotated[str | None, Header()] = None) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "请先登录")
    from app.db import get_user_by_id
    user = get_user_by_id(_token_user_id(authorization.removeprefix("Bearer ")))
    if not user:
        raise HTTPException(401, "账号不存在")
    return user


def require_roles(*roles: str):
    def dependency(user: dict = Depends(current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, "当前账号没有此操作权限")
        return user
    return dependency
