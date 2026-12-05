# 馆藏模块：管理每一本实体图书的条码、位置和流通状态。
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text

from backend.auth import admin, current_user
from backend.books import lock_book
from backend.database import engine, one, rows, write
from backend.schemas import Copy, CopyUpdate, Id, InventoryStatus


router = APIRouter(prefix="/copies")


# 从视图读取动态可借状态，不需要在 Python 中重复计算。
@router.get("", name="copies")
def list_copies(book_id: Id | None = None, user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn, """
            SELECT id, book_id, title, barcode, location, inventory_status, status, active_loan_id
            FROM v_copy_status
            WHERE (:book IS NULL OR book_id = :book) AND (:is_admin OR book_active)
            ORDER BY id
        """, {"book": book_id, "is_admin": user["role"] == "admin"})


@router.post("", status_code=201, name="add_copy")
def create_copy(data: Copy, user=Depends(admin)):
    def insert(conn):
        lock_book(conn, data.book_id)
        result = conn.execute(text("""
            INSERT INTO book_copies (book_id, barcode, location)
            VALUES (:book_id, :barcode, :location)
        """), data.model_dump())
        return {"id": result.lastrowid}
    return write(user["id"], insert)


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
        # 与借还过程保持书目 → 单册的锁序。加锁后读取单册的最新状态。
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
        conn.execute(text("""
            UPDATE book_copies
            SET barcode = :barcode, location = :location, inventory_status = :inventory_status
            WHERE id = :id
        """), data.model_dump(mode="json") | {"id": copy_id})
        return {"id": copy_id}
    return write(user["id"], update)
