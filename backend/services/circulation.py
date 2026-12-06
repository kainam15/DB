"""借还、续借及预约业务规则。事务和锁仍由 InnoDB 提供。"""
from datetime import timedelta

from fastapi import HTTPException

from backend.database import one, write
from backend.errors import BUSINESS_ERRORS
from backend.services.audit import change


def reject(code):
    status, detail = BUSINESS_ERRORS[code]
    raise HTTPException(status, detail)


def by_id(conn, table, row_id, columns, *, lock=True):
    # table/columns 仅由本模块内部常量提供。
    suffix = " FOR UPDATE" if lock else ""
    return one(conn, f"SELECT {columns} FROM {table} WHERE id = :id{suffix}", {"id": row_id})


def active_reader(conn, user_id):
    if not one(conn, "SELECT id FROM users WHERE id = :id AND role = 'reader' AND is_active FOR UPDATE",
               {"id": user_id}):
        reject("reader_unavailable")


def lock_copy(conn, copy_id):
    """保持读者 → 书目 → 单册 → 借阅/预约的统一锁顺序。"""
    ref = by_id(conn, "book_copies", copy_id, "book_id", lock=False)
    if ref is None:
        reject("copy_missing")
    book_id = ref["book_id"]
    book = by_id(conn, "books", book_id, "is_active")
    copy = by_id(conn, "book_copies", copy_id, "inventory_status")
    if copy is None:
        reject("copy_missing")
    return book_id, book["is_active"], copy["inventory_status"]


def rules(conn):
    return one(conn, "SELECT max_books, loan_days, max_renewals FROM borrowing_rules WHERE id = 1 FOR SHARE")


def now(conn):
    return one(conn, "SELECT CURRENT_TIMESTAMP AS value")["value"]


def borrow(user_id, copy_id, actor_id):
    def operation(conn):
        active_reader(conn, user_id)
        book_id, book_active, inventory = lock_copy(conn, copy_id)
        if not book_active or inventory != "circulating":
            reject("copy_unavailable")
        if one(conn, "SELECT id FROM loans WHERE active_copy_id = :id FOR UPDATE", {"id": copy_id}):
            reject("copy_already_borrowed")
        rule = rules(conn)
        count = one(conn, """SELECT COUNT(*) AS total FROM loans
            WHERE user_id = :id AND returned_at IS NULL FOR UPDATE""", {"id": user_id})["total"]
        if count >= rule["max_books"]:
            reject("borrow_limit")
        hold = one(conn, """SELECT id, user_id FROM reservations WHERE book_id = :id AND status = 'waiting'
            ORDER BY id LIMIT 1 FOR UPDATE""", {"id": book_id})
        if hold and hold["user_id"] != user_id:
            reject("reserved_for_other")
        borrowed = now(conn)
        result = change(conn, actor_id, "loans", "insert", """INSERT INTO loans
            (user_id, copy_id, borrowed_at, due_at) VALUES (:user, :copy, :borrowed, :due)""",
                        {"user": user_id, "copy": copy_id, "borrowed": borrowed,
                         "due": borrowed + timedelta(days=rule["loan_days"])})
        if hold:
            change(conn, actor_id, "reservations", "update", """UPDATE reservations
                SET status = 'fulfilled', closed_at = :now WHERE id = :id""",
                   {"now": borrowed, "id": hold["id"]}, hold["id"])
        return {"id": result.lastrowid}
    return write(operation)


def lock_loan(conn, loan_id, actor_id, is_admin):
    ref = by_id(conn, "loans", loan_id, "user_id, copy_id", lock=False)
    if ref is None or (not is_admin and ref["user_id"] != actor_id):
        reject("loan_missing")
    reader = by_id(conn, "users", ref["user_id"], "is_active")
    book_id, book_active, inventory = lock_copy(conn, ref["copy_id"])
    loan = by_id(conn, "loans", loan_id, "user_id, due_at, returned_at, renewal_count")
    if loan is None:
        reject("loan_missing")
    return loan, reader["is_active"], book_id, book_active, inventory


def return_book(loan_id, actor_id):
    def operation(conn):
        loan, *_ = lock_loan(conn, loan_id, actor_id, True)
        if loan["returned_at"] is not None:
            reject("already_returned")
        change(conn, actor_id, "loans", "update", """UPDATE loans SET returned_at = CURRENT_TIMESTAMP
            WHERE id = :id AND returned_at IS NULL""", {"id": loan_id}, loan_id)
        return {"status": "returned"}
    return write(operation)


def renew(loan_id, actor_id, is_admin):
    def operation(conn):
        loan, reader_active, book_id, book_active, inventory = lock_loan(conn, loan_id, actor_id, is_admin)
        if (loan["returned_at"] is not None or loan["due_at"] < now(conn)
                or not reader_active or not book_active or inventory != "circulating"):
            reject("renew_unavailable")
        rule = rules(conn)
        if loan["renewal_count"] >= rule["max_renewals"]:
            reject("renew_limit")
        if one(conn, """SELECT id FROM reservations WHERE book_id = :book AND status = 'waiting'
            AND user_id <> :user ORDER BY id LIMIT 1 FOR UPDATE""",
               {"book": book_id, "user": loan["user_id"]}):
            reject("reserved_for_other")
        due = loan["due_at"] + timedelta(days=rule["loan_days"])
        count = loan["renewal_count"] + 1
        change(conn, actor_id, "loans", "update", """UPDATE loans SET due_at = :due, renewal_count = :count
            WHERE id = :id""", {"due": due, "count": count, "id": loan_id}, loan_id)
        return {"due_at": due, "renewal_count": count}
    return write(operation)


def reserve(book_id, actor_id):
    def operation(conn):
        active_reader(conn, actor_id)
        book = by_id(conn, "books", book_id, "is_active")
        if not book or not book["is_active"] or not one(conn, """SELECT id FROM book_copies
            WHERE book_id = :id AND inventory_status = 'circulating' ORDER BY id LIMIT 1 FOR UPDATE""",
                                                         {"id": book_id}):
            reject("reservation_unavailable")
        if one(conn, """SELECT id FROM reservations WHERE book_id = :book AND user_id = :user
            AND waiting_slot = 1 FOR UPDATE""", {"book": book_id, "user": actor_id}):
            reject("reservation_exists")
        result = change(conn, actor_id, "reservations", "insert",
                        "INSERT INTO reservations (user_id, book_id) VALUES (:user, :book)",
                        {"user": actor_id, "book": book_id})
        return {"id": result.lastrowid}
    return write(operation)


def cancel(reservation_id, actor_id, is_admin):
    def operation(conn):
        ref = by_id(conn, "reservations", reservation_id, "user_id, book_id", lock=False)
        if ref is None or (not is_admin and ref["user_id"] != actor_id):
            reject("reservation_missing")
        by_id(conn, "users", ref["user_id"], "id")
        by_id(conn, "books", ref["book_id"], "id")
        result = change(conn, actor_id, "reservations", "update", """UPDATE reservations
            SET status = 'cancelled', closed_at = CURRENT_TIMESTAMP WHERE id = :id AND status = 'waiting'""",
                        {"id": reservation_id}, reservation_id)
        if not result.rowcount:
            reject("reservation_closed")
        return {"status": "cancelled"}
    return write(operation)
