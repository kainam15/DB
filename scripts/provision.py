"""Provision the development service and SQL laboratory roles."""

import os

from backend.passwords import password_hash
from scripts.migrate import DATABASE
from scripts.maintenance_audit import audit_insert_rows
from scripts.mysql_local import import_sql


APP_USER = "library_app"
LAB_USER = "library"
DEMO_USERS = (("admin", "图书管理员", "admin"), ("student", "演示读者", "reader"),
              ("student2", "第二位读者", "reader"))


def demo_password():
    return os.getenv("DEMO_PASSWORD", "demo1234")


def load_new_database(port, password, *, demo):
    import_sql(port, password, DATABASE / "01-schema.sql")
    import_sql(port, password, DATABASE / "default-rules.sql")
    if demo:
        import_sql(port, password, DATABASE / "02-seed.sql")


def seed_demo_accounts(conn, *, audit=True):
    # Keep existing users, passwords and disabled status on repeat runs.
    conn.begin()
    try:
        with conn.cursor() as cur:
            for username, name, role in DEMO_USERS:
                cur.execute("SELECT id FROM users WHERE username=%s", (username,))
                if cur.fetchone() is None:
                    cur.execute("INSERT INTO users(username,name,role,password_hash) VALUES (%s,%s,%s,%s)",
                                (username, name, role, password_hash(demo_password())))
                    if audit:
                        audit_insert_rows(cur, "users", "id=%s", (cur.lastrowid,))
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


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
    conn.begin()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT role FROM users WHERE username=%s", (username,))
            account = cur.fetchone()
            if account is None:
                cur.execute("INSERT INTO users(username,name,role,password_hash) VALUES (%s,%s,'admin',%s)",
                            (username, name, password_hash(password)))
                audit_insert_rows(cur, "users", "id=%s", (cur.lastrowid,))
            elif account[0] != "admin":
                raise RuntimeError("Administrator username belongs to a reader.")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise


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
            "loans": "SELECT, INSERT (user_id,copy_id,borrowed_at,due_at), UPDATE (returned_at,due_at,renewal_count)",
            "reservations": "SELECT, INSERT (user_id,book_id), UPDATE (status,closed_at)",
            "v_loan_details": "SELECT",
            "v_current_loans": "SELECT",
            "v_copy_status": "SELECT",
            "audit_logs": "SELECT, INSERT (table_name,row_id,action,actor_id,db_account,before_data,after_data)",
            "schema_migrations": "SELECT",
        }
        for target, privileges in grants.items():
            cur.execute(f"GRANT {privileges} ON library.{target} TO 'library_runtime'")
        cur.execute("GRANT SELECT ON library.books TO 'library_lab'")
        cur.execute("GRANT CREATE TEMPORARY TABLES ON library.* TO 'library_lab'")
        cur.execute("GRANT 'library_runtime' TO 'library_app'@'localhost'")
        cur.execute("GRANT 'library_lab' TO 'library'@'localhost'")
        cur.execute("SET DEFAULT ROLE 'library_runtime' TO 'library_app'@'localhost'")
        cur.execute("SET DEFAULT ROLE 'library_lab' TO 'library'@'localhost'")
