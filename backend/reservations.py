# 预约模块：查看预约队列、创建预约、取消预约；写操作由存储过程负责。
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import current_user
from backend.database import call_procedure, engine, one, rows
from backend.schemas import DEFAULT_PAGE_SIZE, Id, Page, PageSize, Reserve


router = APIRouter(prefix="/reservations")
# waiting：待处理；fulfilled：借出后兑现；cancelled：已取消。
ReservationStatus = Literal["waiting", "fulfilled", "cancelled"]


# GET /api/reservations：管理员查看全部，读者仅查看自己的记录。
@router.get("", name="reservations")
def list_reservations(status: ReservationStatus | None = None, page: Page | None = None,
                      size: PageSize = DEFAULT_PAGE_SIZE, user=Depends(current_user)):
    conditions = []
    params = {}
    if user["role"] != "admin":
        conditions.append("user_id = :user_id")
        params["user_id"] = user["id"]
    if status is not None:
        conditions.append("status = :status")
        params["status"] = status
    source = "FROM reservations"
    if conditions:
        source += "\nWHERE " + " AND ".join(conditions)
    selected = f"SELECT id, user_id, book_id, status, created_at, closed_at\n{source}\nORDER BY id DESC"
    with engine.connect() as conn:
        if page is not None:
            total = one(conn, f"SELECT COUNT(*) AS total\n{source}", params)["total"]
            selected += "\nLIMIT :size OFFSET :offset"
            params |= {"size": size, "offset": (page - 1) * size}
        # 队列顺位包含同书目的所有待处理预约，外层才按当前用户筛选显示结果。
        # 先确定当前页，再为这一页计算顺位。idx_reservation_queue 支持书目、状态和编号范围。
        items = rows(conn, f"""
            SELECT r.id, r.user_id, u.name AS reader, r.book_id, b.title, r.status, r.created_at, r.closed_at,
                   CASE WHEN r.status = 'waiting' THEN (
                       SELECT COUNT(*)
                       FROM reservations q
                       WHERE q.book_id = r.book_id AND q.status = 'waiting' AND q.id <= r.id
                   ) END AS queue_position
            FROM ({selected}) r
            JOIN books b ON b.id = r.book_id
            JOIN users u ON u.id = r.user_id
            ORDER BY r.id DESC
        """, params)
    if page is None:
        return items
    return {"items": items, "total": total, "page": page, "size": size}


# 读者按书目预约（不是按单册）；sp_reserve 检查馆藏及重复预约。
@router.post("", status_code=201, name="reserve")
def create_reservation(data: Reserve, user=Depends(current_user)):
    if user["role"] != "reader":
        raise HTTPException(403, "请使用读者账号预约")
    return call_procedure("CALL sp_reserve(:book, :reader)", {"book": data.book_id, "reader": user["id"]}, user["id"])


# 将记录编号、操作者及管理员标志传给过程，由其验证归属和状态。
@router.post("/{reservation_id}/cancel")
def cancel_reservation(reservation_id: Id, user=Depends(current_user)):
    params = {"id": reservation_id, "actor": user["id"], "admin": user["role"] == "admin"}
    return call_procedure("CALL sp_cancel_reservation(:id, :actor, :admin)", params, user["id"])
