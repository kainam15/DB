from urllib.parse import urlencode

from smoke import call

from . import login, unique_tag


def run(instance):
    a = login("admin")["token"]
    s = login("student")["token"]
    tag = unique_tag()
    category = call("/categories", "POST", {"name": f"测试分类{tag}"}, a, 201)["id"]
    call("/categories", "POST", {"name": "\t "}, a, 422)
    call(f"/categories/{category}", "PUT", {"name": f"新分类{tag}"}, a)
    book_data = {"isbn": f"B{tag}", "title": f"自动化索引{tag}", "author": "李测试", "category_id": category}
    call("/books", "POST", book_data, s, 403)
    book = call("/books", "POST", book_data, a, 201)["id"]
    conflict = call("/books", "POST", book_data, a, 409)
    assert conflict["detail"] == "唯一编号或名称已存在"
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
    lost = call("/copies", "POST", {"book_id": book, "barcode": f"A{tag}-2", "location": "架位 C"}, a, 201)["id"]
    call(f"/copies/{lost}", "PUT", {"barcode": f"A{tag}-2", "location": "架位 C", "inventory_status": "lost"}, a)
    categories = call("/categories", token=s)
    assert call("/categories?page=1&size=1", token=s) == {
        "items": categories[:1], "total": len(categories), "page": 1, "size": 1,
    }
    copies = call(f"/copies?book_id={book}", token=s)
    assert [row["id"] for row in copies] == [copy, lost]
    assert call(f"/copies?book_id={book}&page=2&size=1", token=s) == {
        "items": copies[1:], "total": 2, "page": 2, "size": 1,
    }
    assert call(f"/copies?status=available&q={tag}&page=1&size=1&include_total=false", token=s) == {
        "items": copies[:1], "next": False, "page": 1, "size": 1,
    }
    assert call(f"/copies?status=lost&id={lost}", token=a) == copies[1:]
    call("/copies?status=invalid", token=a, expected=422)
    call(f"/books/{book}/status", "PATCH", {"is_active": False}, a)
    assert call(f"/copies?status=inactive&id={copy}", token=a)[0]["status"] == "inactive"
    assert call(f"/copies?book_id={book}&page=1", token=s)["total"] == 0
    call(f"/books/{book}/status", "PATCH", {"is_active": True}, a)

    temporary = call("/books", "POST", book_data | {"isbn": f"D{tag}"}, a, 201)["id"]
    call(f"/books/{temporary}", "DELETE", token=a)
    empty_category = call("/categories", "POST", {"name": f"待删除{tag}"}, a, 201)["id"]
    call(f"/categories/{empty_category}", "DELETE", token=a)
    check_book_pagination(instance, a, s, tag)
    print("PASS: book/category/copy management, all search modes and book pagination")


def check_book_pagination(instance, admin, reader, tag):
    prefix = f"P{tag}"
    count = 201
    with instance.root() as conn, conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO books (isbn, title, author, category_id, is_active)
            VALUES (%s, %s, '分页测试', 1, %s)
        """, [(f"{prefix}{index:03}", f"分页书目 {index}", index < count) for index in range(1, count + 1)])

    path = f"/books?q={prefix}"
    legacy = call(f"{path}&limit=200", token=admin)
    assert isinstance(legacy, list) and len(legacy) == 200
    first = call(f"{path}&page=1&size=20", token=admin)
    assert first == {"items": legacy[:20], "page": 1, "size": 20, "total": count}
    last = call(f"{path}&page=11&size=20", token=admin)
    assert last["total"] == count and [row["isbn"] for row in last["items"]] == [f"{prefix}201"]
    assert not last["items"][0]["is_active"]
    visible = call(f"{path}&page=11&size=20", token=reader)
    assert visible["total"] == 200 and not visible["items"]
    missing = call(f"{path}-missing&page=1", token=admin)
    assert missing["total"] == 0 and not missing["items"]
    call(f"{path}&page=0", token=admin, expected=422)
    call(f"{path}&page=1&size=101", token=admin, expected=422)

    call(f"/books/{last['items'][0]['id']}", "DELETE", token=admin)
    after_delete = call(f"{path}&page=11&size=20", token=admin)
    assert after_delete["total"] == 200 and not after_delete["items"]
