"""维护脚本中的显式批量审计，与实际数据写入共用事务。"""
from backend.services.audit import FIELDS


def json_snapshot(table):
    fields = FIELDS[table]
    return "JSON_OBJECT(" + ", ".join(f"'{field}', {field}" for field in fields) + ")"


def audit_insert_rows(cur, table, where, params):
    """where 仅来自维护脚本中的固定 SQL；参数绑定到本批新增记录。"""
    cur.execute(f"""
        INSERT INTO audit_logs (table_name,row_id,action,actor_id,db_account,before_data,after_data)
        SELECT %s,id,'insert',NULL,USER(),NULL,{json_snapshot(table)}
        FROM {table} WHERE {where}
    """, (table, *params))


def audit_publisher_update(cur, book_ids, publisher):
    """更新本批新书并记录真实的变更前后快照。"""
    if not book_ids:
        return
    placeholders = ", ".join(["%s"] * len(book_ids))
    cur.execute(f"SELECT id FROM books WHERE id IN ({placeholders}) FOR UPDATE", tuple(book_ids))
    assert len(cur.fetchall()) == len(book_ids)
    snapshot = json_snapshot("books")
    cur.execute(f"""
        INSERT INTO audit_logs (table_name,row_id,action,actor_id,db_account,before_data,after_data)
        SELECT 'books',id,'update',NULL,USER(),{snapshot},JSON_SET({snapshot}, '$.publisher', %s)
        FROM books WHERE id IN ({placeholders})
    """, (publisher, *book_ids))
    cur.execute(f"UPDATE books SET publisher=%s WHERE id IN ({placeholders})", (publisher, *book_ids))
