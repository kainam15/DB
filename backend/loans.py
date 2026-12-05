# 借阅模块：查询记录；借出、归还、续借交由 MySQL 存储过程执行。
from datetime import date, datetime, time
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import admin, current_user
from backend.database import call_procedure, engine, one, rows
from backend.schemas import DEFAULT_PAGE_SIZE, Borrow, Id, Page, PageSize, SearchTerm
from backend.search import escape_like_pattern


router = APIRouter(prefix="/loans")
LoanStatus = Literal["borrowed", "overdue", "returned", "current"]
LoanSort = Literal["id", "borrowed_at", "due_at", "returned_at", "title"]


# GET /api/loans：支持状态、关键词、日期、排序及分页。
@router.get("", name="loans")
def list_loans(status: LoanStatus | None = None, q: SearchTerm = "", user_id: Id | None = None,
               borrowed_from: date | None = None, borrowed_through: date | None = None, sort: LoanSort = "id",
               order: Literal["asc", "desc"] = "desc", page: Page | None = None,
               size: PageSize = DEFAULT_PAGE_SIZE, user=Depends(current_user)):
    if borrowed_from and borrowed_through and borrowed_from > borrowed_through:
        raise HTTPException(422, "借出日期范围无效")
    if user["role"] != "admin":
        if user_id is not None and user_id != user["id"]:
            raise HTTPException(403, "只能查询自己的借阅记录")
        user_id = user["id"]
    # 将实际填写的条件拼接成 WHERE，用户输入通过绑定参数传递。
    conditions = []
    params = {}
    if user_id is not None:
        conditions.append("user_id = :user_id")
        params["user_id"] = user_id
    # current 仅查未归还记录，其他状态从完整借阅详情视图筛选。
    view = "v_current_loans" if status == "current" else "v_loan_details"
    if status not in (None, "current"):
        conditions.append("status = :status")
        params["status"] = status
    if keyword := q.strip():
        conditions.append("(title LIKE :q ESCAPE '!' OR barcode LIKE :q ESCAPE '!' OR reader LIKE :q ESCAPE '!')")
        params["q"] = escape_like_pattern(keyword)
    if borrowed_from:
        conditions.append("borrowed_at >= :start")
        params["start"] = datetime.combine(borrowed_from, time.min)
    if borrowed_through:
        conditions.append("borrowed_at <= :end")
        params["end"] = datetime.combine(borrowed_through, time.max)
    source = f"FROM {view}"
    if conditions:
        source += "\nWHERE " + "\n  AND ".join(conditions)
    # 排序列与方向来自固定选项，第二排序键保证同一日期的记录分页顺序稳定。
    sql = f"SELECT *\n{source}\nORDER BY {sort} {order}"
    if sort != "id":
        sql += f", id {order}"
    with engine.connect() as conn:
        if page is None:
            return rows(conn, sql, params)
        total = one(conn, f"SELECT COUNT(*) AS total\n{source}", params)["total"]
        items = rows(conn, sql + "\nLIMIT :size OFFSET :offset",
                     params | {"size": size, "offset": (page - 1) * size})
    return {"items": items, "total": total, "page": page, "size": size}


# 管理员办理借出，额度与预约优先权由 sp_borrow 检查。
@router.post("", status_code=201, name="borrow")
def borrow_copy(data: Borrow, user=Depends(admin)):
    return call_procedure("CALL sp_borrow(:user_id, :copy_id)", data.model_dump(), user["id"])


# 管理员归还图书，由 sp_return 修改实还时间并释放在借占位。
@router.post("/{loan_id}/return", name="return_book")
def return_loan(loan_id: Id, user=Depends(admin)):
    return call_procedure("CALL sp_return(:id)", {"id": loan_id}, user["id"])


# 续借由 sp_renew 检查记录归属、逾期、次数及预约限制。
@router.post("/{loan_id}/renew")
def renew_loan(loan_id: Id, user=Depends(current_user)):
    params = {"id": loan_id, "actor": user["id"], "admin": user["role"] == "admin"}
    return call_procedure("CALL sp_renew(:id, :actor, :admin)", params, user["id"])
