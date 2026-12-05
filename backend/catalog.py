from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text

from backend.auth import admin, current_user
from backend.database import engine, one, rows, write
from backend.schemas import ActiveStatus, Book, Category, Copy, CopyUpdate, Id
from backend.search import candidate_books


router = APIRouter()
SearchMode = Literal["contains", "prefix", "isbn", "fulltext"]


@router.get("/books")
def books(q: str = Query("", max_length=200), match: SearchMode = "contains",
          limit: int | None = Query(None, ge=1, le=200), offset: int = Query(0, ge=0, le=2000000),
          user=Depends(current_user)):
    q = q.strip()
    query, params = candidate_books(q, match) if q else (None, {})
    hits = f" JOIN ({query}) hits USING (id)" if query else ""
    visibility = " WHERE b.is_active" if user["role"] != "admin" else ""
    page = " ORDER BY b.id"
    if limit is not None:
        page += " LIMIT :limit OFFSET :offset"
        params.update(limit=limit, offset=offset)
    with engine.connect() as conn:
        return rows(conn, f"""SELECT result.*,g.name AS category,
            COUNT(c.id) AS total, COUNT(CASE WHEN c.status='available' THEN 1 END) AS available,
            COUNT(CASE WHEN c.inventory_status='circulating' THEN 1 END) AS circulating
            FROM (SELECT b.* FROM books b{hits}{visibility}{page}) result
            JOIN categories g ON g.id=result.category_id
            LEFT JOIN v_copy_status c ON c.book_id=result.id
            GROUP BY result.id,result.isbn,result.title,result.author,result.publisher,
                     result.category_id,result.is_active,g.name
            ORDER BY result.id""", params)


@router.post("/books", status_code=201)
def add_book(data: Book, user=Depends(admin)):
    def insert(conn):
        result = conn.execute(text("""INSERT INTO books(isbn,title,author,publisher,category_id)
            VALUES(:isbn,:title,:author,:publisher,:category_id)"""), data.model_dump())
        return {"id": result.lastrowid}
    return write(user["id"], insert)


def lock_book(conn, book_id):
    book = one(conn, "SELECT id,is_active FROM books WHERE id=:id FOR UPDATE", {"id": book_id})
    if book is None:
        raise HTTPException(404, "图书不存在")
    return book


@router.put("/books/{book_id}")
def update_book(book_id: Id, data: Book, user=Depends(admin)):
    def update(conn):
        lock_book(conn, book_id)
        conn.execute(text("""UPDATE books SET isbn=:isbn,title=:title,author=:author,
            publisher=:publisher,category_id=:category_id WHERE id=:id"""), data.model_dump() | {"id": book_id})
        return {"id": book_id}
    return write(user["id"], update)


@router.patch("/books/{book_id}/status")
def set_book_status(book_id: Id, data: ActiveStatus, user=Depends(admin)):
    def update(conn):
        lock_book(conn, book_id)
        if not data.is_active and one(conn, "SELECT id FROM reservations WHERE book_id=:id AND status='waiting' LIMIT 1",
                                      {"id": book_id}):
            raise HTTPException(409, "请先处理该图书的待处理预约")
        conn.execute(text("UPDATE books SET is_active=:active WHERE id=:id"), {"active": data.is_active, "id": book_id})
        return {"is_active": data.is_active}
    return write(user["id"], update)


@router.delete("/books/{book_id}")
def delete_book(book_id: Id, user=Depends(admin)):
    def delete(conn):
        lock_book(conn, book_id)
        conn.execute(text("DELETE FROM books WHERE id=:id"), {"id": book_id})
        return {"id": book_id}
    return write(user["id"], delete)


@router.get("/categories")
def categories(user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn, "SELECT id,name FROM categories ORDER BY id")


@router.post("/categories", status_code=201)
def add_category(data: Category, user=Depends(admin)):
    def insert(conn):
        result = conn.execute(text("INSERT INTO categories(name) VALUES(:name)"), data.model_dump())
        return {"id": result.lastrowid}
    return write(user["id"], insert)


@router.put("/categories/{category_id}")
def update_category(category_id: Id, data: Category, user=Depends(admin)):
    def update(conn):
        result = conn.execute(text("UPDATE categories SET name=:name WHERE id=:id"),
                              data.model_dump() | {"id": category_id})
        if not result.rowcount:
            raise HTTPException(404, "分类不存在")
        return {"id": category_id}
    return write(user["id"], update)


@router.delete("/categories/{category_id}")
def delete_category(category_id: Id, user=Depends(admin)):
    def delete(conn):
        result = conn.execute(text("DELETE FROM categories WHERE id=:id"), {"id": category_id})
        if not result.rowcount:
            raise HTTPException(404, "分类不存在")
        return {"id": category_id}
    return write(user["id"], delete)


@router.get("/copies")
def copies(book_id: Id | None = None, user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn, """SELECT id,book_id,title,barcode,location,inventory_status,status,active_loan_id
            FROM v_copy_status WHERE (:book IS NULL OR book_id=:book)
            AND (:is_admin OR book_active) ORDER BY id""", {"book": book_id, "is_admin": user["role"] == "admin"})


@router.post("/copies", status_code=201)
def add_copy(data: Copy, user=Depends(admin)):
    def insert(conn):
        lock_book(conn, data.book_id)
        result = conn.execute(text("INSERT INTO book_copies(book_id,barcode,location) VALUES(:book_id,:barcode,:location)"),
                              data.model_dump())
        return {"id": result.lastrowid}
    return write(user["id"], insert)


@router.put("/copies/{copy_id}")
def update_copy(copy_id: Id, data: CopyUpdate, user=Depends(admin)):
    def update(conn):
        copy = one(conn, "SELECT book_id FROM book_copies WHERE id=:id", {"id": copy_id})
        if copy is None:
            raise HTTPException(404, "馆藏不存在")
        lock_book(conn, copy["book_id"])
        # Lock the current state after locking the title, even at REPEATABLE READ.
        copy = one(conn, "SELECT inventory_status FROM book_copies WHERE id=:id FOR UPDATE", {"id": copy_id})
        if copy["inventory_status"] == "retired" and data.inventory_status != "retired":
            raise HTTPException(409, "报废馆藏无法恢复流通")
        if data.inventory_status == "retired":
            active = one(conn, "SELECT active_loan_id FROM v_copy_status WHERE id=:id FOR SHARE", {"id": copy_id})
            if active["active_loan_id"] is not None:
                raise HTTPException(409, "请先归还借阅中的馆藏")
        conn.execute(text("""UPDATE book_copies SET barcode=:barcode,location=:location,
            inventory_status=:inventory_status WHERE id=:id"""), data.model_dump() | {"id": copy_id})
        return {"id": copy_id}
    return write(user["id"], update)
