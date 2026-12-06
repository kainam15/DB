from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.migrate import DATABASE, migrate
from scripts.provision import seed_demo_accounts

from . import expect_mysql, application_services


def legacy_upgrade(instance):
    instance.initialize(legacy=True)
    with instance.root() as conn, conn.cursor() as cur:
        seed_demo_accounts(conn, audit=False)
        cur.execute("CREATE USER 'library'@'localhost' IDENTIFIED BY %s", (instance.lab_password,))
        cur.execute("GRANT ALL PRIVILEGES ON library.* TO 'library'@'localhost'")
        cur.execute("""INSERT INTO loans(user_id,copy_id,borrowed_at,due_at,returned_at) VALUES
            (2,1,'2020-01-01','2020-02-01','2020-02-03'),(3,1,'2020-02-04','2020-03-04',NULL)""")
        cur.execute("UPDATE borrowing_rules SET max_books=101 WHERE id=1")
        try:
            migrate(conn)
        except RuntimeError as exc:
            assert "1–100" in str(exc)
        else:
            raise AssertionError("Invalid legacy data was accepted")
        cur.execute("SELECT COUNT(*) FROM schema_migrations")
        assert cur.fetchone()[0] == 0
        cur.execute("UPDATE borrowing_rules SET max_books=5 WHERE id=1")
        queries = ("SELECT id,username,password_hash,role FROM users ORDER BY id",
                   "SELECT id,isbn,title,author,publisher,category_id FROM books ORDER BY id",
                   "SELECT id,book_id,barcode,location FROM book_copies ORDER BY id",
                   "SELECT id,user_id,copy_id,borrowed_at,due_at,returned_at,active_copy_id FROM loans ORDER BY id")
        before = []
        for query in queries:
            cur.execute(query)
            before.append(cur.fetchall())
        # 先模拟真实的 004 旧版库，再升级至 005；保留原始历史审计。
        with TemporaryDirectory() as directory:
            old = Path(directory)
            (old / "migrations").mkdir()
            copy2(DATABASE / "01-schema.sql", old / "01-schema.sql")
            for path in sorted((DATABASE / "migrations").glob("*.sql")):
                if path.name.startswith("005_"):
                    break
                copy2(path, old / "migrations" / path.name)
            with patch("scripts.migrate.DATABASE", old):
                migrate(conn)
        cur.execute("UPDATE categories SET name=name WHERE id=1")
        cur.execute("SELECT * FROM audit_logs ORDER BY id")
        history = cur.fetchall()
        assert history
        instance.upgrade()
        instance.upgrade()
        cur.execute("SELECT * FROM audit_logs ORDER BY id")
        assert cur.fetchall() == history
        for query, expected in zip(queries, before):
            cur.execute(query)
            assert cur.fetchall() == expected, query
        cur.execute("SELECT COUNT(*) FROM schema_migrations WHERE applied_at IS NOT NULL AND LENGTH(checksum)=64")
        assert cur.fetchone()[0] == 6
        cur.execute("SELECT checksum FROM schema_migrations WHERE version='004'")
        checksum = cur.fetchone()[0]
        cur.execute("UPDATE schema_migrations SET checksum=REPEAT('0',64) WHERE version='004'")
        try:
            migrate(conn)
        except RuntimeError as exc:
            assert "checksum changed" in str(exc)
        else:
            raise AssertionError("Changed migration checksum was accepted")
        finally:
            cur.execute("UPDATE schema_migrations SET checksum=%s WHERE version='004'", (checksum,))

        cur.execute("SELECT overdue_days FROM v_loan_details WHERE id=1")
        assert cur.fetchone()[0] == 2
        cur.execute("SELECT COUNT(*) FROM information_schema.ROUTINES WHERE ROUTINE_SCHEMA=DATABASE()")
        assert cur.fetchone()[0] == 0
        cur.execute("SELECT COUNT(*) FROM information_schema.TRIGGERS WHERE TRIGGER_SCHEMA=DATABASE()")
        assert cur.fetchone()[0] == 0
        expect_mysql(cur, "UPDATE borrowing_rules SET loan_days=366 WHERE id=1", 3819)
        expect_mysql(cur, "INSERT INTO categories(name) VALUES (CONCAT(' ',CHAR(9)))", 3819)
        expect_mysql(cur, "INSERT INTO loans(user_id,copy_id,due_at) VALUES(2,1,CURRENT_TIMESTAMP)", 1062)
        # Retain the migrated record, while freeing its copy for subsequent tests.
        with application_services(instance) as service:
            assert service.return_book(2, 1) == {"status": "returned"}
    print("PASS: legacy migration, repeat, checksums, old accounts/loans, storage constraints and overdue days")
