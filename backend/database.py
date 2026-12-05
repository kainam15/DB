from contextlib import contextmanager
import os
from pathlib import Path
import time

from fastapi import HTTPException
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import DBAPIError

from backend.errors import BUSINESS_ERRORS, RETRYABLE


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


@contextmanager
def actor_context(conn, actor_id):
    # 连接池会复用连接。清除审计触发器读到的操作者，避免串到下一次请求。
    conn.execute(text("SET @library_actor_id=:actor_id"), {"actor_id": actor_id})
    try:
        yield
    finally:
        if not conn.invalidated:
            conn.execute(text("SET @library_actor_id=NULL"))


def write(actor_id, operation):
    def transaction():
        with engine.begin() as conn, actor_context(conn, actor_id):
            return operation(conn)
    return retry_transaction(transaction)


def call_procedure(sql, params, actor_id):
    def transaction():
        # 流通过程自行开启、提交和回滚事务，每次重试重新取得连接。
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn, actor_context(conn, actor_id):
            return one(conn, sql, params)

    try:
        return retry_transaction(transaction)
    except DBAPIError as exc:
        args = exc.orig.args
        if len(args) >= 2 and args[0] == 1644 and args[1] in BUSINESS_ERRORS:
            status, detail = BUSINESS_ERRORS[args[1]]
            raise HTTPException(status, detail) from exc
        raise
