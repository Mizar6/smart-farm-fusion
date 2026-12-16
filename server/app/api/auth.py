"""登录接口：复用 cropdisease.user 表。"""
from fastapi import APIRouter, Body
from sqlalchemy import text

from app.db.session import engine
from app.utils.response import fail, success

router = APIRouter(prefix="/api/auth", tags=["登录"])


@router.post("/login")
def login(payload: dict = Body(...)):
    username = str(payload.get("username", "")).strip()
    password = str(payload.get("password", "")).strip()
    if not username or not password:
        return fail("请输入用户名和密码")

    with engine.connect() as conn:
        row = conn.execute(
            text(
                "SELECT id, username, name, role, avatar, email, tel "
                "FROM `user` WHERE username = :u AND password = :p LIMIT 1"
            ),
            {"u": username, "p": password},
        ).mappings().first()

    if not row:
        return fail("用户名或密码不正确")
    return success(dict(row), "登录成功")
