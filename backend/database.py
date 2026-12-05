from contextlib import contextmanager
import os
from pathlib import Path
import time

from fastapi import HTTPException
from sqlalchemy import URL, create_engine, text
from sqlalchemy.exc import DBAPIError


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
RETRYABLE = {1205, 1213}
BUSINESS_ERRORS = {
    "reader_unavailable": (404, "读者不存在或已停用"),
    "copy_missing": (404, "馆藏不存在"),
    "copy_unavailable": (409, "该馆藏已停用、遗失或报废"),
    "copy_already_borrowed": (409, "该馆藏已经借出"),
    "borrow_limit": (409, "已达到借阅上限"),
    "reserved_for_other": (409, "其他读者在预约队列中优先"),
    "loan_missing": (404, "借阅记录不存在"),
    "already_returned": (409, "该图书已经归还"),
    "renew_unavailable": (409, "该借阅已归还、逾期或暂停流通"),
    "renew_limit": (409, "已达到续借上限"),
    "reservation_unavailable": (409, "该图书暂不可预约"),
    "reservation_exists": (409, "已有该图书的待处理预约"),
    "reservation_missing": (404, "预约不存在"),
    "reservation_closed": (409, "预约已处理"),
}


def rows(conn, sql, params=None):
    return [dict(row) for row in conn.execute(text(sql), params or {}).mappings()]


def one(conn, sql, params=None):
    row = conn.execute(text(sql), params or {}).mappings().first()
    return dict(row) if row is not None else None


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
        # The public routines own START TRANSACTION, COMMIT and ROLLBACK.
        with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn, actor_context(conn, actor_id):
            return one(conn, sql, params)

    try:
        return retry_transaction(transaction)
    except DBAPIError as exc:
        code, message = exc.orig.args[:2]
        if code == 1644 and message in BUSINESS_ERRORS:
            status, detail = BUSINESS_ERRORS[message]
            raise HTTPException(status, detail) from exc
        raise
