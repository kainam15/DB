from datetime import date, datetime, time, timedelta
import json
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import admin
from backend.database import engine, one, rows
from backend.schemas import DEFAULT_PAGE_SIZE, Id, Page, PageSize


router = APIRouter()
AuditTable = Literal["users", "categories", "books", "book_copies", "borrowing_rules", "loans", "reservations"]


@router.get("/audit-logs", name="audit_logs")
def list_audit_logs(table: AuditTable | None = None, action: Literal["insert", "update", "delete"] | None = None,
                    row_id: Id | None = None, page: Page = 1, size: PageSize = DEFAULT_PAGE_SIZE, user=Depends(admin)):
    filters = {k: v for k, v in {"table_name": table, "action": action, "row_id": row_id}.items() if v is not None}
    where = "\nWHERE " + " AND ".join(f"{column} = :{column}" for column in filters) if filters else ""
    with engine.connect() as conn:
        total = one(conn, f"SELECT COUNT(*) AS total\nFROM audit_logs{where}", filters)["total"]
        items = rows(conn, f"SELECT *\nFROM audit_logs{where}\nORDER BY id DESC\nLIMIT :size OFFSET :offset",
                     filters | {"size": size, "offset": (page - 1) * size})
    for item in items:
        for field in ("before_data", "after_data"):
            if isinstance(item[field], str):
                item[field] = json.loads(item[field])
    return {"items": items, "total": total, "page": page, "size": size}


@router.get("/stats", name="statistics")
def get_circulation_statistics(start: date | None = None, end: date | None = None, user=Depends(admin)):
    with engine.connect() as conn:
        end = end or one(conn, "SELECT CURRENT_DATE AS today")["today"]
        start = start or end - timedelta(days=min(29, end.toordinal() - 1))
        if start.year < 1000 or start > end:
            raise HTTPException(422, "统计日期范围无效")
        period = {"start": datetime.combine(start, time.min), "end": datetime.combine(end, time.max)}
        counts = one(conn, """
            SELECT COUNT(*) AS loan_count, COUNT(CASE WHEN overdue_days > 0 THEN 1 END) AS overdue_count
            FROM v_loan_details
            WHERE borrowed_at BETWEEN :start AND :end
        """, period)
        popular = rows(conn, """
            SELECT book_id, title, COUNT(*) AS loan_count
            FROM v_loan_details
            WHERE borrowed_at BETWEEN :start AND :end
            GROUP BY book_id, title
            ORDER BY loan_count DESC, book_id
            LIMIT 10
        """, period)
        # 馆藏利用率是当前快照，日期范围只影响借出量、逾期率和排行榜。
        usage = one(conn, """
            SELECT COUNT(*) AS circulating_count, COUNT(CASE WHEN status = 'borrowed' THEN 1 END) AS on_loan_count
            FROM v_copy_status
            WHERE book_active AND inventory_status = 'circulating'
        """)
    return {"start": start, "end": end, **counts, **usage, "popular": popular,
            "overdue_rate": counts["overdue_count"] / (counts["loan_count"] or 1),
            "utilization_rate": usage["on_loan_count"] / (usage["circulating_count"] or 1)}
