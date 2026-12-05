from smoke import call

from . import login, unique_tag


def run():
    tag = unique_tag()
    a = login("admin")["token"]
    username = f"Reader{tag}"
    data = {"username": username, "name": "新读者"}
    reader = call("/readers", "POST", data | {"password": "test-password"}, a, 201)["id"]
    token = login(username, "test-password")["token"]
    call(f"/readers/{reader}", "PUT", data | {"name": "读者新姓名"}, a)
    call(f"/readers/{reader}/password", "PUT", {"password": "updated-password"}, a)
    call("/books", token=token, expected=401)
    token = login(username, "updated-password")["token"]
    call(f"/readers/{reader}/status", "PATCH", {"is_active": False}, a)
    result = call(f"/readers?q={tag}&page=1&size=1", token=a)
    assert result == {"items": [{"id": reader, "username": username, "name": "读者新姓名", "is_active": 0}],
                      "page": 1, "size": 1, "total": 1}
    assert call(f"/readers?id={reader}&is_active=true&page=1&size=1&include_total=false", token=a) == {
        "items": [], "page": 1, "size": 1, "next": False,
    }
    options = call("/readers?q=student&page=1&size=1&include_total=false", token=a)
    assert options["next"] and len(options["items"]) == 1 and "total" not in options
    assert call("/readers?q=%25", token=a) == []
    call("/readers?page=1", token=login("student")["token"], expected=403)
    call("/books", token=token, expected=401)
    call("/login", "POST", {"username": username, "password": "updated-password"}, expected=401)
    call(f"/readers/{reader}/status", "PATCH", {"is_active": True}, a)
    call("/books", token=token, expected=401)
    login(username, "updated-password")
    audit = call(f"/audit-logs?table=users&row_id={reader}", token=a)
    assert any(row["after_data"].get("credential_changed") for row in audit["items"])
    assert "password_hash" not in str(audit) and "updated-password" not in str(audit)
    print("PASS: reader account management and token invalidation")
