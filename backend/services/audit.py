"""应用层审计：与业务操作共用同一个数据库事务，不记录凭据。"""
import json
from datetime import date, datetime

from sqlalchemy import text

# 显式白名单：防止以后新增敏感列时意外进入审计快照。
FIELDS = {
    "users": ("username", "name", "role", "is_active"),
    "categories": ("name",),
    "books": ("isbn", "title", "author", "publisher", "category_id", "is_active"),
    "book_copies": ("book_id", "barcode", "location", "inventory_status"),
    "borrowing_rules": ("max_books", "loan_days", "max_renewals"),
    "loans": ("user_id", "copy_id", "borrowed_at", "due_at", "returned_at", "renewal_count"),
    "reservations": ("user_id", "book_id", "created_at", "closed_at", "status"),
}


def snapshot(conn, table, row_id):
    fields = FIELDS[table]
    columns = ", ".join(fields + (("password_hash",) if table == "users" else ()))
    row = conn.execute(text(f"SELECT {columns} FROM {table} WHERE id = :id FOR UPDATE"),
                       {"id": row_id}).mappings().first()
    return dict(row) if row is not None else None


def encode(data):
    if data is None:
        return None

    def convert(value):
        if isinstance(value, datetime):
            return value.isoformat(sep=" ")
        if isinstance(value, date):
            return value.isoformat()
        raise TypeError(type(value))

    return json.dumps(data, default=convert, ensure_ascii=False)


def change(conn, actor_id, table, action, sql, params, row_id=None):
    """执行单行写入并显式追加快照。调用者必须持有业务事务。"""
    if table not in FIELDS or action not in ("insert", "update", "delete"):
        raise ValueError("Unknown audited mutation")
    before = None if action == "insert" else snapshot(conn, table, row_id)
    result = conn.execute(text(sql), params)
    if not result.rowcount:
        return result
    if action == "insert":
        row_id = result.lastrowid
    after = None if action == "delete" else snapshot(conn, table, row_id)
    if table == "users":
        old_hash = before.pop("password_hash") if before is not None else None
        new_hash = after.pop("password_hash") if after is not None else None
        if action == "update":
            after["credential_changed"] = int(old_hash != new_hash)
    conn.execute(text("""
        INSERT INTO audit_logs (table_name, row_id, action, actor_id, db_account, before_data, after_data)
        VALUES (:table, :id, :action, :actor, USER(), :before, :after)
    """), {"table": table, "id": row_id, "action": action, "actor": actor_id,
            "before": encode(before), "after": encode(after)})
    return result
