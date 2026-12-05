from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from backend.auth import admin, current_user
from backend.database import call_procedure, engine, one, rows, write
from backend.schemas import Borrow, Id, Reserve, Rules
from backend.search import literal_pattern


router = APIRouter()
LoanStatus = Literal["borrowed", "overdue", "returned", "current"]
LoanSort = Literal["id", "borrowed_at", "due_at", "returned_at", "title"]
ReservationStatus = Literal["waiting", "fulfilled", "cancelled"]


@router.get("/rules")
def rules(user=Depends(current_user)):
    with engine.connect() as conn:
        return one(conn, "SELECT max_books,loan_days,max_renewals FROM borrowing_rules WHERE id=1")


@router.put("/rules")
def update_rules(data: Rules, user=Depends(admin)):
    def update(conn):
        conn.execute(text("""UPDATE borrowing_rules SET max_books=:max_books,loan_days=:loan_days,
            max_renewals=COALESCE(:max_renewals,max_renewals) WHERE id=1"""), data.model_dump())
        return one(conn, "SELECT max_books,loan_days,max_renewals FROM borrowing_rules WHERE id=1")
    return write(user["id"], update)


@router.get("/loans")
def loans(status: LoanStatus | None = None, q: str = Query("", max_length=200), user_id: Id | None = None,
          borrowed_from: date | None = None, borrowed_through: date | None = None, sort: LoanSort = "id",
          order: Literal["asc", "desc"] = "desc", page: int | None = Query(None, ge=1, le=100000),
          size: int = Query(20, ge=1, le=100), user=Depends(current_user)):
    if borrowed_from and borrowed_through and borrowed_from > borrowed_through:
        raise HTTPException(422, "借出日期范围无效")
    if user["role"] != "admin":
        if user_id is not None and user_id != user["id"]:
            raise HTTPException(403, "只能查询自己的借阅记录")
        user_id = user["id"]
    conditions = []
    params = {}
    if user_id is not None:
        conditions.append("user_id=:user_id")
        params["user_id"] = user_id
    view = "v_current_loans" if status == "current" else "v_loan_details"
    if status not in (None, "current"):
        conditions.append("status=:status")
        params["status"] = status
    if q.strip():
        conditions.append("(title LIKE :q ESCAPE '!' OR barcode LIKE :q ESCAPE '!' OR reader LIKE :q ESCAPE '!')")
        params["q"] = literal_pattern(q.strip())
    if borrowed_from:
        conditions.append("borrowed_at>=:start")
        params["start"] = datetime.combine(borrowed_from, time.min)
    if borrowed_through:
        conditions.append("borrowed_at<=:end")
        params["end"] = datetime.combine(borrowed_through, time.max)
    where = " WHERE " + " AND ".join(conditions) if conditions else ""
    sql = f"SELECT * FROM {view}{where} ORDER BY {sort} {order}"
    if sort != "id":
        sql += f", id {order}"
    with engine.connect() as conn:
        if page is None:
            return rows(conn, sql, params)
        total = one(conn, f"SELECT COUNT(*) AS total FROM {view}{where}", params)["total"]
        items = rows(conn, sql + " LIMIT :size OFFSET :offset", params | {"size": size, "offset": (page - 1) * size})
        return {"items": items, "total": total, "page": page, "size": size}


@router.post("/loans", status_code=201)
def borrow(data: Borrow, user=Depends(admin)):
    return call_procedure("CALL sp_borrow(:user_id,:copy_id)", data.model_dump(), user["id"])


@router.post("/loans/{loan_id}/return")
def return_book(loan_id: Id, user=Depends(admin)):
    return call_procedure("CALL sp_return(:id)", {"id": loan_id}, user["id"])


@router.post("/loans/{loan_id}/renew")
def renew_loan(loan_id: Id, user=Depends(current_user)):
    params = {"id": loan_id, "actor": user["id"], "admin": user["role"] == "admin"}
    return call_procedure("CALL sp_renew(:id,:actor,:admin)", params, user["id"])


@router.get("/reservations")
def reservations(status: ReservationStatus | None = None, user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn, """SELECT r.id,r.user_id,u.name AS reader,r.book_id,b.title,r.status,r.created_at,r.closed_at,
            CASE WHEN r.status='waiting' THEN (SELECT COUNT(*) FROM reservations q
                WHERE q.book_id=r.book_id AND q.status='waiting' AND q.id<=r.id) END AS queue_position
            FROM reservations r JOIN books b ON b.id=r.book_id JOIN users u ON u.id=r.user_id
            WHERE (:admin OR r.user_id=:id) AND (:status IS NULL OR r.status=:status)
            ORDER BY r.id DESC""", {"admin": user["role"] == "admin", "id": user["id"], "status": status})


@router.post("/reservations", status_code=201)
def reserve(data: Reserve, user=Depends(current_user)):
    if user["role"] != "reader":
        raise HTTPException(403, "请使用读者账号预约")
    return call_procedure("CALL sp_reserve(:book,:reader)", {"book": data.book_id, "reader": user["id"]}, user["id"])


@router.post("/reservations/{reservation_id}/cancel")
def cancel_reservation(reservation_id: Id, user=Depends(current_user)):
    params = {"id": reservation_id, "actor": user["id"], "admin": user["role"] == "admin"}
    return call_procedure("CALL sp_cancel_reservation(:id,:actor,:admin)", params, user["id"])
