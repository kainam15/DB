from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import uuid
from urllib.parse import urlencode

from scripts.provision import demo_password
from smoke import call


def login(username, password=None):
    return call("/login", "POST", {"username": username, "password": password or demo_password()})


def main():
    admin = login("admin")
    student, other = login("student"), login("student2")
    a, s, o = admin["token"], student["token"], other["token"]
    s_id, o_id = student["user"]["id"], other["user"]["id"]
    tag = uuid.uuid4().hex[:8]
    category = call("/categories", "POST", {"name": f"测试分类{tag}"}, a, 201)["id"]
    call("/categories", "POST", {"name": "\t "}, a, 422)
    call(f"/categories/{category}", "PUT", {"name": f"新分类{tag}"}, a)
    book_data = {"isbn": f"B{tag}", "title": f"自动化索引{tag}", "author": "李测试", "category_id": category}
    call("/books", "POST", book_data, s, 403)
    book = call("/books", "POST", book_data, a, 201)["id"]
    call("/books", "POST", book_data, a, 409)
    call(f"/books/{book}", "PUT", book_data | {"publisher": "课程出版社"}, a)
    call(f"/categories/{category}", "DELETE", token=a, expected=409)

    for keyword, mode in ((tag, "contains"), ("自动化索引", "prefix"), ("自动化索引", "fulltext"), (f"B{tag}", "isbn")):
        matched = call("/books?" + urlencode({"q": keyword, "match": mode, "limit": 20}), token=s)
        assert any(row["id"] == book for row in matched), (keyword, mode, matched)
    assert call("/books?q=%25", token=a) == []
    assert [row["id"] for row in call("/books?limit=1&offset=1", token=s)] == [2]
    barcode = f"A{tag}"
    details = {"barcode": barcode, "location": "架位 A"}
    copy = call("/copies", "POST", {"book_id": book, **details}, a, 201)["id"]
    call(f"/books/{book}", "DELETE", token=a, expected=409)
    call(f"/copies/{copy}", "PUT", details | {"location": "架位 B", "inventory_status": "circulating"}, a)

    body = {"book_id": book}
    hold = call("/reservations", "POST", body, s, 201)["id"]
    second = call("/reservations", "POST", body, o, 201)["id"]
    call("/reservations", "POST", body, s, 409)
    call(f"/reservations/{hold}/cancel", "POST", token=o, expected=404)
    assert [(row["id"], row["queue_position"]) for row in call("/reservations?status=waiting", token=o)] == [(second, 2)]
    call(f"/books/{book}/status", "PATCH", {"is_active": False}, a, 409)
    call(f"/readers/{o_id}/status", "PATCH", {"is_active": False}, a, 409)
    call("/loans", "POST", {"user_id": o_id, "copy_id": copy}, a, 409)
    loan = call("/loans", "POST", {"user_id": s_id, "copy_id": copy}, a, 201)["id"]
    assert call("/reservations?status=fulfilled", token=s)[0]["id"] == hold
    assert call("/reservations?status=waiting", token=o)[0]["queue_position"] == 1
    call(f"/loans/{loan}/renew", "POST", token=o, expected=404)
    call(f"/loans/{loan}/renew", "POST", token=s, expected=409)
    call(f"/reservations/{second}/cancel", "POST", token=o)
    record = call(f"/loans?page=1&size=1&status=current&q={tag}&sort=due_at&order=asc", token=s)
    assert record["total"] == 1 and record["items"][0]["id"] == loan
    assert call(f"/loans?page=2&size=1&q={tag}", token=s)["items"] == []
    call(f"/loans?user_id={s_id}", token=o, expected=403)
    call("/loans?borrowed_from=2027-01-01&borrowed_through=2020-01-01", token=s, expected=422)
    call("/loans?sort=invalid", token=s, expected=422)
    renewed = call(f"/loans/{loan}/renew", "POST", token=s)
    assert renewed["renewal_count"] == 1
    assert datetime.fromisoformat(renewed["due_at"]) - datetime.fromisoformat(record["items"][0]["due_at"]) == timedelta(days=30)
    call(f"/loans/{loan}/renew", "POST", token=s, expected=409)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "retired"}, a, 409)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "lost"}, a)
    assert call(f"/copies?book_id={book}", token=a)[0]["status"] == "lost"
    call(f"/books/{book}/status", "PATCH", {"is_active": False}, a)
    assert call(f"/books?q={tag}", token=s) == []
    call(f"/loans/{loan}/return", "POST", token=a)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "retired"}, a)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "circulating"}, a, 409)

    temporary = call("/books", "POST", book_data | {"isbn": f"D{tag}"}, a, 201)["id"]
    call(f"/books/{temporary}", "DELETE", token=a)
    empty_category = call("/categories", "POST", {"name": f"待删除{tag}"}, a, 201)["id"]
    call(f"/categories/{empty_category}", "DELETE", token=a)
    reader_checks(admin, tag)
    concurrent_checks(a, o_id)

    call("/audit-logs", token=s, expected=403)
    call("/stats", token=s, expected=403)
    audit = call(f"/audit-logs?table=books&action=delete&row_id={temporary}", token=a)
    assert audit["total"] == 1 and audit["items"][0]["before_data"]["isbn"] == f"D{tag}"
    assert audit["items"][0]["actor_id"] == admin["user"]["id"]
    report = call("/stats", token=a)
    assert report["loan_count"] >= 3 and report["popular"]
    assert report["on_loan_count"] == 0 and report["circulating_count"] >= 5
    assert 0 <= report["overdue_rate"] <= 1
    old = call("/stats?start=2020-01-01&end=2020-03-01", token=a)
    assert old["loan_count"] == old["overdue_count"] == 2 and old["overdue_rate"] == 1
    print("PASS: catalog/categories/copies, reader sessions, FIFO holds, renewals, paging, audit and statistics")


def reader_checks(admin, tag):
    a = admin["token"]
    username = f"Reader{tag}"
    data = {"username": username, "name": "新读者"}
    reader = call("/readers", "POST", data | {"password": "test-password"}, a, 201)["id"]
    token = login(username, "test-password")["token"]
    call(f"/readers/{reader}", "PUT", data | {"name": "读者新姓名"}, a)
    call(f"/readers/{reader}/password", "PUT", {"password": "updated-password"}, a)
    call("/books", token=token, expected=401)
    token = login(username, "updated-password")["token"]
    call(f"/readers/{reader}/status", "PATCH", {"is_active": False}, a)
    call("/books", token=token, expected=401)
    call("/login", "POST", {"username": username, "password": "updated-password"}, expected=401)
    call(f"/readers/{reader}/status", "PATCH", {"is_active": True}, a)
    call("/books", token=token, expected=401)
    login(username, "updated-password")
    audit = call(f"/audit-logs?table=users&row_id={reader}", token=a)
    assert any(row["after_data"].get("credential_changed") for row in audit["items"])
    assert "password_hash" not in str(audit) and "updated-password" not in str(audit)


def race(operations, success, winner_response):
    def attempt(operation):
        try:
            return success, operation()
        except AssertionError as exc:
            path, status, _, body = exc.args[0]
            assert status == 409, (path, status, body)
            return status, body

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(attempt, operations))
    assert sorted(status for status, _ in responses) == [success, 409], responses
    assert any(winner_response(body) for status, body in responses if status == success)
    return next(body for status, body in responses if status == success)


def concurrent_checks(token, reader_id):
    original = call("/rules", token=token)
    call("/rules", "PUT", {"max_books": 101, "loan_days": 30}, token, 422)
    call("/rules", "PUT", original | {"max_books": 1}, token)

    def borrow(copy):
        return call("/loans", "POST", {"user_id": reader_id, "copy_id": copy}, token, 201)

    loan = race([lambda: borrow(1), lambda: borrow(3)], 201, lambda body: "id" in body)["id"]
    assert call(f"/loans?user_id={reader_id}&status=current&page=1", token=token)["total"] == 1

    def return_book():
        return call(f"/loans/{loan}/return", "POST", token=token)

    race([return_book, return_book], 200, lambda body: body["status"] == "returned")
    call("/rules", "PUT", original, token)
    print("PASS: concurrent loan limit across two titles and double return")
