from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from smoke import call

from . import login, unique_tag


def run():
    a = login("admin")["token"]
    student, other = login("student"), login("student2")
    s, o = student["token"], other["token"]
    s_id, o_id = student["user"]["id"], other["user"]["id"]
    tag = unique_tag()
    rules = call("/rules", token=s)
    assert rules["max_renewals"] == 1
    book = call("/books", "POST", {"isbn": f"L{tag}", "title": f"流通测试{tag}", "author": "李测试", "category_id": 1}, a, 201)["id"]
    details = {"barcode": f"L{tag}", "location": "架位 A"}
    copy = call("/copies", "POST", {"book_id": book, **details}, a, 201)["id"]

    body = {"book_id": book}
    hold = call("/reservations", "POST", body, s, 201)["id"]
    second = call("/reservations", "POST", body, o, 201)["id"]
    call("/reservations", "POST", body, s, 409)
    call(f"/reservations/{hold}/cancel", "POST", token=o, expected=404)
    assert [(row["id"], row["queue_position"]) for row in call("/reservations?status=waiting", token=o)] == [(second, 2)]
    queue = call("/reservations?status=waiting&page=1&size=1", token=a)
    assert queue["total"] == 2 and [row["queue_position"] for row in queue["items"]] == [2]
    assert call("/reservations?status=waiting&page=2&size=1", token=a)["items"][0]["id"] == hold
    visible = call("/reservations?status=waiting&page=1&size=1", token=o)
    assert visible["total"] == 1 and visible["items"] == queue["items"]
    call(f"/books/{book}/status", "PATCH", {"is_active": False}, a, 409)
    call(f"/readers/{o_id}/status", "PATCH", {"is_active": False}, a, 409)
    conflict = call("/loans", "POST", {"user_id": o_id, "copy_id": copy}, a, 409)
    assert conflict["detail"] == "其他读者在预约队列中优先"
    loan = call("/loans", "POST", {"user_id": s_id, "copy_id": copy}, a, 201)["id"]
    assert call(f"/copies?status=borrowed&id={copy}", token=a)[0]["active_loan_id"] == loan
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
    assert datetime.fromisoformat(renewed["due_at"]) - datetime.fromisoformat(record["items"][0]["due_at"]) == timedelta(days=rules["loan_days"])
    call(f"/loans/{loan}/renew", "POST", token=s, expected=409)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "retired"}, a, 409)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "lost"}, a)
    assert call(f"/copies?book_id={book}", token=a)[0]["status"] == "lost"
    assert call(f"/copies?status=borrowed&id={copy}", token=a) == []
    call(f"/books/{book}/status", "PATCH", {"is_active": False}, a)
    assert call(f"/books?q={tag}", token=s) == []
    call(f"/loans/{loan}/return", "POST", token=a)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "retired"}, a)
    call(f"/copies/{copy}", "PUT", details | {"inventory_status": "circulating"}, a, 409)

    concurrent_checks(a, o_id)
    print("PASS: borrowing, return, renewal, rules, reservations and loan pagination")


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
    updated = call("/rules", "PUT", {"max_books": 1, "loan_days": original["loan_days"]}, token)
    assert updated == original | {"max_books": 1}

    def borrow(copy):
        return call("/loans", "POST", {"user_id": reader_id, "copy_id": copy}, token, 201)

    try:
        loan = race([lambda: borrow(1), lambda: borrow(3)], 201, lambda body: "id" in body)["id"]
        assert call(f"/loans?user_id={reader_id}&status=current&page=1", token=token)["total"] == 1

        def return_loan():
            return call(f"/loans/{loan}/return", "POST", token=token)

        race([return_loan, return_loan], 200, lambda body: body["status"] == "returned")
    finally:
        call("/rules", "PUT", original, token)
    print("PASS: concurrent loan limit across two titles and double return")
