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
    call("/books", token=token, expected=401)
    call("/login", "POST", {"username": username, "password": "updated-password"}, expected=401)
    call(f"/readers/{reader}/status", "PATCH", {"is_active": True}, a)
    call("/books", token=token, expected=401)
    login(username, "updated-password")
    audit = call(f"/audit-logs?table=users&row_id={reader}", token=a)
    assert any(row["after_data"].get("credential_changed") for row in audit["items"])
    assert "password_hash" not in str(audit) and "updated-password" not in str(audit)
    print("PASS: reader account management and token invalidation")
