# 认证模块：签发登录令牌，检查请求身份和管理员权限。
import hmac
import os
import secrets
import time
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException

from backend.database import engine, one
from backend.passwords import password_matches
from backend.schemas import Login


router = APIRouter()
SECRET = (os.getenv("SESSION_SECRET") or secrets.token_hex(32)).encode()


# 使用服务端密钥签名，防止客户端篡改令牌内容。
def sign(value):
    return hmac.new(SECRET, value.encode(), "sha256").hexdigest()


# Depends(current_user) 在业务函数执行前验证身份；失败返回 401。
def current_user(authorization: Annotated[str | None, Header()] = None):
    try:
        if not authorization or not authorization.startswith("Bearer "):
            raise ValueError()
        uid, expiry, signature = authorization[7:].split(".")
        version, separator, mac = signature.partition("-")
        if not separator or not hmac.compare_digest(mac, sign(f"{uid}.{expiry}.{version}")) or int(expiry) <= time.time():
            raise ValueError()
        with engine.connect() as conn:
            user = one(conn, """
                SELECT id, username, name, role
                FROM users
                WHERE id = :id AND is_active AND auth_version = :version
            """, {"id": int(uid), "version": int(version)})
        if user:
            return user
    except (TypeError, ValueError):
        pass
    raise HTTPException(401, "请先登录")


# 管理员依赖：已登录但角色不符时返回 403。
def admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403, "仅管理员可执行此操作")
    return user


# 登录：查询启用的账号、验证密码，签发有效期为 8 小时的令牌。
@router.post("/login")
def login(data: Login):
    with engine.connect() as conn:
        user = one(conn, """
            SELECT id, username, name, role, password_hash, auth_version
            FROM users
            WHERE username = :username AND is_active
        """, {"username": data.username})
    if not user or not password_matches(data.password, user.pop("password_hash")):
        raise HTTPException(401, "用户名或密码错误")
    value = f"{user['id']}.{int(time.time()) + 8 * 3600}"
    version = user.pop("auth_version")
    return {"token": f"{value}.{version}-{sign(f'{value}.{version}')}", "user": user}
