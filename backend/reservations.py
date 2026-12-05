# 预约模块：查看预约队列、创建预约、取消预约；写操作由存储过程负责。
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import current_user
from backend.database import call_procedure, engine, rows
from backend.schemas import Id, Reserve


router = APIRouter(prefix="/reservations")
# waiting：待处理；fulfilled：借出后兑现；cancelled：已取消。
ReservationStatus = Literal["waiting", "fulfilled", "cancelled"]


# GET /api/reservations：管理员查看全部，读者仅查看自己的记录。
@router.get("", name="reservations")
def list_reservations(status: ReservationStatus | None = None, user=Depends(current_user)):
    with engine.connect() as conn:
        # 队列顺位包含同书目的所有待处理预约，外层才按当前用户筛选显示结果。
        return rows(conn, """
            SELECT r.id, r.user_id, u.name AS reader, r.book_id, b.title, r.status, r.created_at, r.closed_at,
                   CASE WHEN r.status = 'waiting' THEN (
                       SELECT COUNT(*)
                       FROM reservations q
                       WHERE q.book_id = r.book_id AND q.status = 'waiting' AND q.id <= r.id
                   ) END AS queue_position
            FROM reservations r
            JOIN books b ON b.id = r.book_id
            JOIN users u ON u.id = r.user_id
            WHERE (:admin OR r.user_id = :id) AND (:status IS NULL OR r.status = :status)
            ORDER BY r.id DESC
        """, {"admin": user["role"] == "admin", "id": user["id"], "status": status})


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
