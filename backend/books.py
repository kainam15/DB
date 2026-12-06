# 书目模块：图书检索、增删改、上下架；书目与实体单册分开管理。
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.auth import admin, current_user
from backend.database import engine, one, rows, write
from backend.services.audit import change
from backend.schemas import DEFAULT_PAGE_SIZE, ActiveStatus, Book, Id, Page, PageSize, SearchTerm
from backend.search import build_book_search_query


router = APIRouter(prefix="/books")
SearchMode = Literal["contains", "prefix", "isbn", "fulltext"]


# 先找符合条件的书目，再统计每本书的馆藏及可借数量。
@router.get("", name="books")
def list_books(q: SearchTerm = "", match: SearchMode = "contains",
               limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0, le=2000000),
               page: Page | None = None, size: PageSize = DEFAULT_PAGE_SIZE, user=Depends(current_user)):
    q = q.strip()
    candidates, params = build_book_search_query(q, match) if q else (None, {})
    source = "FROM books b"
    if candidates:
        source += f"\nJOIN ({candidates}) hits USING (id)"
    if user["role"] != "admin":
        source += "\nWHERE b.is_active"

    if page is not None:
        limit, offset = size, (page - 1) * size
    book_query = f"SELECT b.*\n{source}\nORDER BY b.id"
    if limit is not None:
        book_query += "\nLIMIT :limit OFFSET :offset"

    # 先分页取书目，再聚合这一页的实体馆藏。总数按相同可见性和搜索条件统计。
    with engine.connect() as conn:
        if page is not None:
            total = one(conn, f"SELECT COUNT(*) AS total\n{source}", params)["total"]
        items = rows(conn, f"""
            SELECT result.*, g.name AS category,
                   COUNT(c.id) AS total,
                   COUNT(CASE WHEN c.status = 'available' THEN 1 END) AS available,
                   COUNT(CASE WHEN c.inventory_status = 'circulating' THEN 1 END) AS circulating
            FROM ({book_query}) result
            JOIN categories g ON g.id = result.category_id
            LEFT JOIN v_copy_status c ON c.book_id = result.id
            GROUP BY result.id, result.isbn, result.title, result.author, result.publisher,
                     result.category_id, result.is_active, g.name
            ORDER BY result.id
        """, params if limit is None else params | {"limit": limit, "offset": offset})
    if page is None:
        return items
    return {"items": items, "total": total, "page": page, "size": size}


# 新增书目不自动新增实体单册；单册由 copies.py 管理。
@router.post("", status_code=201, name="add_book")
def create_book(data: Book, user=Depends(admin)):
    def insert(conn):
        result = change(conn, user["id"], "books", "insert", """
            INSERT INTO books (isbn, title, author, publisher, category_id)
            VALUES (:isbn, :title, :author, :publisher, :category_id)
        """, data.model_dump())
        return {"id": result.lastrowid}
    return write(insert)


# FOR UPDATE 锁定书目行，供同一事务中的修改操作使用。
def lock_book(conn, book_id):
    book = one(conn, """
        SELECT id, is_active
        FROM books
        WHERE id = :id
        FOR UPDATE
    """, {"id": book_id})
    if book is None:
        raise HTTPException(404, "图书不存在")
    return book


@router.put("/{book_id}")
def update_book(book_id: Id, data: Book, user=Depends(admin)):
    def update(conn):
        lock_book(conn, book_id)
        change(conn, user["id"], "books", "update", """
            UPDATE books
            SET isbn = :isbn, title = :title, author = :author,
                publisher = :publisher, category_id = :category_id
            WHERE id = :id
        """, data.model_dump() | {"id": book_id}, book_id)
        return {"id": book_id}
    return write(update)


@router.patch("/{book_id}/status")
def set_book_status(book_id: Id, data: ActiveStatus, user=Depends(admin)):
    def update(conn):
        # 预约服务也先锁书目。停用检查和状态更新必须在同一事务中完成。
        lock_book(conn, book_id)
        if not data.is_active and one(conn, """
            SELECT id
            FROM reservations
            WHERE book_id = :id AND status = 'waiting'
            LIMIT 1 FOR UPDATE
        """, {"id": book_id}):
            raise HTTPException(409, "请先处理该图书的待处理预约")
        change(conn, user["id"], "books", "update", "UPDATE books SET is_active = :active WHERE id = :id", {"active": data.is_active, "id": book_id}, book_id)
        return {"is_active": data.is_active}
    return write(update)


# 删除仍受数据库外键约束，不能随意删除已被引用的记录。
@router.delete("/{book_id}")
def delete_book(book_id: Id, user=Depends(admin)):
    def delete(conn):
        lock_book(conn, book_id)
        change(conn, user["id"], "books", "delete", "DELETE FROM books WHERE id = :id", {"id": book_id}, book_id)
        return {"id": book_id}
    return write(delete)
