"""Provision the development service and SQL laboratory roles."""

import os

from backend.passwords import password_hash
from scripts.migrate import DATABASE
from scripts.mysql_local import import_sql


APP_USER = "library_app"
LAB_USER = "library"
RUNTIME_PROCEDURES = ("sp_borrow", "sp_return", "sp_renew", "sp_reserve", "sp_cancel_reservation")
DEMO_USERS = (("admin", "图书管理员", "admin"), ("student", "演示读者", "reader"),
              ("student2", "第二位读者", "reader"))


def demo_password():
    return os.getenv("DEMO_PASSWORD", "demo1234")


def load_new_database(port, password, *, demo):
    import_sql(port, password, DATABASE / "01-schema.sql")
    import_sql(port, password, DATABASE / "default-rules.sql")
    if demo:
        import_sql(port, password, DATABASE / "02-seed.sql")


def seed_demo_accounts(conn):
    # Keep existing users, passwords and disabled status on repeat runs.
    with conn.cursor() as cur:
        for username, name, role in DEMO_USERS:
            cur.execute("SELECT id FROM users WHERE username=%s", (username,))
            if cur.fetchone() is None:
                cur.execute("INSERT INTO users(username,name,role,password_hash) VALUES (%s,%s,%s,%s)",
                            (username, name, role, password_hash(demo_password())))


def bootstrap_admin(conn):
    username = os.getenv("LIBRARY_ADMIN_USERNAME")
    password = os.getenv("LIBRARY_ADMIN_PASSWORD")
    if username is None and password is None:
        return
    name = os.getenv("LIBRARY_ADMIN_NAME", "图书管理员")
    if not username or not username.strip() or len(username) > 60 or not name.strip() or len(name) > 80:
        raise RuntimeError("Set a nonblank administrator username and display name within 60/80 characters.")
    if not password or not 8 <= len(password) <= 128:
        raise RuntimeError("Set LIBRARY_ADMIN_PASSWORD to 8–128 characters.")
    with conn.cursor() as cur:
        cur.execute("SELECT role FROM users WHERE username=%s", (username,))
        account = cur.fetchone()
        if account is None:
            cur.execute("INSERT INTO users(username,name,role,password_hash) VALUES (%s,%s,'admin',%s)",
                        (username, name, password_hash(password)))
        elif account[0] != "admin":
            raise RuntimeError("Administrator username belongs to a reader.")


def provision_roles(conn, app_password, lab_password):
    with conn.cursor() as cur:
        cur.execute("CREATE ROLE IF NOT EXISTS 'library_runtime', 'library_lab'")
        cur.execute("CREATE USER IF NOT EXISTS 'library_app'@'localhost' IDENTIFIED BY %s", (app_password,))
        cur.execute("CREATE USER IF NOT EXISTS 'library'@'localhost' IDENTIFIED BY %s", (lab_password,))
        # The former local launcher granted this entire schema to the laboratory account.
        cur.execute("""SELECT 1 FROM information_schema.SCHEMA_PRIVILEGES
            WHERE GRANTEE=%s AND TABLE_SCHEMA='library' LIMIT 1""", ("'library'@'localhost'",))
        if cur.fetchone():
            cur.execute("REVOKE ALL PRIVILEGES ON library.* FROM 'library'@'localhost'")

        grants = {
            "users": "SELECT, INSERT (username,name,password_hash), UPDATE (username,name,password_hash,is_active,auth_version)",
            "books": "SELECT, INSERT (isbn,title,author,publisher,category_id), "
                     "UPDATE (isbn,title,author,publisher,category_id,is_active), DELETE",
            "categories": "SELECT, INSERT (name), UPDATE (name), DELETE",
            "book_copies": "SELECT, INSERT (book_id,barcode,location), UPDATE (barcode,location,inventory_status)",
            "borrowing_rules": "SELECT, UPDATE (max_books,loan_days,max_renewals)",
            "reservations": "SELECT",
            "v_loan_details": "SELECT",
            "v_current_loans": "SELECT",
            "v_copy_status": "SELECT",
            "audit_logs": "SELECT",
        }
        for target, privileges in grants.items():
            cur.execute(f"GRANT {privileges} ON library.{target} TO 'library_runtime'")
        for procedure in RUNTIME_PROCEDURES:
            grant_runtime_procedure(cur, procedure)
        cur.execute("GRANT SELECT ON library.books TO 'library_lab'")
        cur.execute("GRANT CREATE TEMPORARY TABLES ON library.* TO 'library_lab'")
        cur.execute("GRANT 'library_runtime' TO 'library_app'@'localhost'")
        cur.execute("GRANT 'library_lab' TO 'library'@'localhost'")
        cur.execute("SET DEFAULT ROLE 'library_runtime' TO 'library_app'@'localhost'")
        cur.execute("SET DEFAULT ROLE 'library_lab' TO 'library'@'localhost'")


def grant_runtime_procedure(cursor, name):
    cursor.execute(f"GRANT EXECUTE ON PROCEDURE library.{name} TO 'library_runtime'")
