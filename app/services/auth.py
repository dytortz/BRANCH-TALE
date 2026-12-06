"""D8：作者端口令。

只是门闩，不是用户系统（D-008/D-009）：
- 配置了口令 → 必须先在 /author/login 输入，Cookie 里存 HMAC token；
- 没配置口令 → 只允许本机 IP 访问。
"""
from __future__ import annotations

import hashlib
import hmac

from fastapi import HTTPException, Request

from app.config import settings

COOKIE_NAME = "sw_author"
COOKIE_MAX_AGE = 60 * 60 * 24 * 7  # 7 天

LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost"}


def author_token(password: str | None = None) -> str:
    secret = password if password is not None else settings.author_password
    return hmac.new(
        secret.encode("utf-8"), b"storyweave-author", hashlib.sha256
    ).hexdigest()


def is_local(request: Request) -> bool:
    client = request.client
    return bool(client and client.host in LOCAL_HOSTS)


def check_password(value: str) -> bool:
    if not settings.author_password:
        return False
    return hmac.compare_digest(value, settings.author_password)


def is_authorized(request: Request) -> bool:
    if not settings.author_password:
        return is_local(request)
    token = request.cookies.get(COOKIE_NAME)
    return bool(token) and hmac.compare_digest(token, author_token())


def require_author(request: Request) -> None:
    """挂在整个 /author 路由组上：放行或跳登录。"""
    if is_authorized(request):
        return
    if not settings.author_password:
        raise HTTPException(
            status_code=403, detail="作者端未设置口令时仅本机可访问"
        )
    raise HTTPException(
        status_code=303,
        headers={"Location": f"/author/login?next={request.url.path}"},
    )