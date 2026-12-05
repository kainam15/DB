import pymysql

from . import expect_mysql


def privileges(instance):
    with instance.app() as conn, conn.cursor() as cur:
        cur.execute("SELECT status,overdue_days FROM v_loan_details WHERE id=1")
        assert cur.fetchone() == ("returned", 2)
        for sql in ("CREATE TABLE unauthorized (id INT)", "SELECT * FROM loans", "DELETE FROM audit_logs",
                    "INSERT INTO users(username,name,password_hash,role) VALUES ('x','x','x','admin')"):
            try:
                cur.execute(sql)
            except pymysql.MySQLError as exc:
                assert exc.args[0] in (1142, 1143), (sql, exc.args)
            else:
                raise AssertionError(f"Runtime role allowed: {sql}")
    with instance.lab() as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM books")
        assert cur.fetchone()[0] >= 4
        cur.execute("CREATE TEMPORARY TABLE allowed (id INT PRIMARY KEY)")
        expect_mysql(cur, "INSERT INTO categories(name) VALUES ('denied')", 1142)
        expect_mysql(cur, "SELECT password_hash FROM users", 1142)
    print("PASS: runtime and lab role grants, denied writes, views")
