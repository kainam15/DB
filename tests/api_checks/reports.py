from smoke import call

from . import login, unique_tag


def run(instance):
    admin, reader = login("admin"), login("student")
    a, s = admin["token"], reader["token"]
    call("/audit-logs", token=s, expected=403)
    call("/stats", token=s, expected=403)
    isbn = f"D{unique_tag()}"
    book = call("/books", "POST", {"isbn": isbn, "title": "审计测试", "author": "测试", "category_id": 1},
                a, 201)["id"]
    call(f"/books/{book}", "DELETE", token=a)
    audit = call(f"/audit-logs?table=books&action=delete&row_id={book}", token=a)
    assert audit["total"] == 1 and audit["items"][0]["before_data"]["isbn"] == isbn
    assert audit["items"][0]["actor_id"] == admin["user"]["id"]

    loan = call("/loans", "POST", {"user_id": reader["user"]["id"], "copy_id": 1}, a, 201)["id"]
    call(f"/loans/{loan}/return", "POST", token=a)
    report = call("/stats", token=a)
    assert report["loan_count"] >= 1 and report["popular"]
    assert report["on_loan_count"] == 0 and report["circulating_count"] >= 5
    assert 0 <= report["overdue_rate"] <= 1

    with instance.root() as conn, conn.cursor() as cursor:
        cursor.execute("""
            INSERT INTO loans (user_id, copy_id, borrowed_at, due_at, returned_at)
            VALUES (2, 1, '2021-01-01', '2021-02-01', '2021-02-03'),
                   (3, 1, '2021-02-04', '2021-02-14', '2021-02-15')
        """)
    old = call("/stats?start=2021-01-01&end=2021-03-01", token=a)
    assert old["loan_count"] == old["overdue_count"] == 2 and old["overdue_rate"] == 1
    print("PASS: audit actor and snapshots, circulation statistics and historical overdue rates")
