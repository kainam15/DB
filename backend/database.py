import os
from pathlib import Path
import time

from fastapi import HTTPException
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import DBAPIError

from backend.errors import RETRYABLE


def database_url():
    configured = os.getenv("DATABASE_URL")
    if configured:
        return configured
    path = Path(__file__).resolve().parents[1] / ".local/mysql-app-password"
    password = path.read_text(encoding="ascii").strip() if path.exists() else None
    return URL.create("mysql+pymysql", username="library_app", password=password,
                      host="127.0.0.1", port=int(os.getenv("LIBRARY_DB_PORT", "3308")),
                      database="library", query={"charset": "utf8mb4"})


engine = create_engine(database_url(), pool_pre_ping=True)


def rows(conn, sql, params=None):
    return [dict(row) for row in conn.execute(text(sql), params or {}).mappings()]


def one(conn, sql, params=None):
    row = conn.execute(text(sql), params or {}).mappings().first()
    return dict(row) if row is not None else None


def list_rows(conn, columns, source, order, params, page, size, *, include_total=True):
    sql = f"SELECT {columns}\n{source}\nORDER BY {order}"
    if page is None:
        return rows(conn, sql, params)
    result = {"page": page, "size": size}
    if include_total:
        result["total"] = one(conn, f"SELECT COUNT(*) AS total\n{source}", params)["total"]
    items = rows(conn, sql + "\nLIMIT :limit OFFSET :offset",
                 params | {"limit": size if include_total else size + 1, "offset": (page - 1) * size})
    if not include_total:
        result["next"] = len(items) > size
    return result | {"items": items[:size]}


def retry_transaction(operation, *, attempts=3):
    for attempt in range(attempts):
        try:
            return operation()
        except DBAPIError as exc:
            if exc.orig.args[0] not in RETRYABLE or exc.connection_invalidated or attempt + 1 == attempts:
                raise
            time.sleep(0.025 * 2**attempt)


def write(operation):
    """每次尝试建立完整事务；业务与审计共同提交或回滚。"""
    def transaction():
        with engine.begin() as conn:
            # 不允许热重载后的新代码对旧版数据库进行写入。
            try:
                ready = one(conn, "SELECT version FROM schema_migrations WHERE version = '005' AND applied_at IS NOT NULL FOR SHARE")
            except DBAPIError as exc:
                if exc.orig.args[0] not in (1142, 1143, 1146):
                    raise
                ready = None
            if not ready:
                raise HTTPException(503, "请重新启动系统以完成数据库版本升级")
            return operation(conn)
    return retry_transaction(transaction)
