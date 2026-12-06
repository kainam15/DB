# 馆藏模块：管理每一本实体图书的条码、位置和流通状态。
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException

from backend.auth import admin, current_user
from backend.books import lock_book
from backend.database import engine, list_rows, one, write
from backend.services.audit import change
from backend.schemas import DEFAULT_PAGE_SIZE, Copy, CopyUpdate, Id, InventoryStatus, Page, PageSize, SearchTerm
from backend.search import escape_like_pattern


router = APIRouter(prefix="/copies")
CopyStatus = Literal["available", "borrowed", "inactive", "lost", "retired"]


# 从视图读取动态可借状态，不需要在 Python 中重复计算。
@router.get("", name="copies")
def list_copies(book_id: Id | None = None, id: Id | None = None, status: CopyStatus | None = None,
                q: SearchTerm = "", page: Page | None = None, size: PageSize = DEFAULT_PAGE_SIZE,
                include_total: bool = True, user=Depends(current_user)):
    conditions = []
    params = {}
    for field, value in {"book_id": book_id, "id": id, "status": status}.items():
        if value is not None:
            conditions.append(f"{field} = :{field}")
            params[field] = value
    if user["role"] != "admin":
        conditions.append("book_active")
    if keyword := q.strip():
        conditions.append("(barcode LIKE :q ESCAPE '!' OR title LIKE :q ESCAPE '!')")
        params["q"] = escape_like_pattern(keyword)
    source = "FROM v_copy_status"
    if conditions:
        source += "\nWHERE " + " AND ".join(conditions)
    with engine.connect() as conn:
        return list_rows(conn, "id, book_id, title, barcode, location, inventory_status, status, active_loan_id",
                         source, "id", params, page, size, include_total=include_total)


@router.post("", status_code=201, name="add_copy")
def create_copy(data: Copy, user=Depends(admin)):
    def insert(conn):
        lock_book(conn, data.book_id)
        result = change(conn, user["id"], "book_copies", "insert", """
            INSERT INTO book_copies (book_id, barcode, location)
            VALUES (:book_id, :barcode, :location)
        """, data.model_dump())
        return {"id": result.lastrowid}
    return write(insert)


# 更新单册信息；报废不可逆，尚未归还的单册不能报废。
@router.put("/{copy_id}")
def update_copy(copy_id: Id, data: CopyUpdate, user=Depends(admin)):
    def update(conn):
        copy = one(conn, """
            SELECT book_id
            FROM book_copies
            WHERE id = :id
        """, {"id": copy_id})
        if copy is None:
            raise HTTPException(404, "馆藏不存在")
        lock_book(conn, copy["book_id"])
        # 与借还服务保持书目 → 单册的锁序。加锁后读取单册的最新状态。
        copy = one(conn, """
            SELECT inventory_status
            FROM book_copies
            WHERE id = :id
            FOR UPDATE
        """, {"id": copy_id})
        if data.inventory_status != InventoryStatus.RETIRED and copy["inventory_status"] == InventoryStatus.RETIRED:
            raise HTTPException(409, "报废馆藏无法恢复流通")
        if data.inventory_status == InventoryStatus.RETIRED:
            active = one(conn, """
                SELECT active_loan_id
                FROM v_copy_status
                WHERE id = :id
                FOR SHARE
            """, {"id": copy_id})
            if active["active_loan_id"] is not None:
                raise HTTPException(409, "请先归还借阅中的馆藏")
        change(conn, user["id"], "book_copies", "update", """
            UPDATE book_copies
            SET barcode = :barcode, location = :location, inventory_status = :inventory_status
            WHERE id = :id
        """, data.model_dump(mode="json") | {"id": copy_id}, copy_id)
        return {"id": copy_id}
    return write(update)
