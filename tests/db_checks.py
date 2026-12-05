from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pymysql
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import DBAPIError

from scripts.backup import archive, coordinate, restore, snapshot
from scripts.disposable_db import isolated
from scripts.migrate import migrate
from scripts.provision import seed_demo_accounts


def expect_mysql(cursor, sql, code, args=None):
    try:
        cursor.execute(sql, args)
    except pymysql.MySQLError as exc:
        assert exc.args[0] == code, (sql, exc.args)
    else:
        raise AssertionError(f"Expected MySQL error {code}: {sql}")


def legacy_upgrade(instance):
    instance.initialize(legacy=True)
    with instance.root() as conn, conn.cursor() as cur:
        seed_demo_accounts(conn)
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
        instance.upgrade()
        instance.upgrade()
        for query, expected in zip(queries, before):
            cur.execute(query)
            assert cur.fetchall() == expected, query
        cur.execute("SELECT COUNT(*) FROM schema_migrations WHERE applied_at IS NOT NULL AND LENGTH(checksum)=64")
        assert cur.fetchone()[0] == 5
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

        cur.execute("""SELECT fn_overdue_days('2020-01-01','2020-01-01 00:00:01'),
                       fn_overdue_days('2020-01-01','2020-01-02 00:00:01'),
                       fn_overdue_days('2020-01-02','2020-01-01')""")
        assert cur.fetchone() == (1, 2, 0)
        expect_mysql(cur, "UPDATE borrowing_rules SET loan_days=366 WHERE id=1", 3819)
        expect_mysql(cur, "INSERT INTO categories(name) VALUES (CONCAT(' ',CHAR(9)))", 3819)
        expect_mysql(cur, "INSERT INTO loans(user_id,copy_id,due_at) VALUES(2,1,CURRENT_TIMESTAMP)", 1062)
        # Retain the migrated record, while freeing its copy for subsequent tests.
        cur.execute("CALL sp_return(2)")
        cur.fetchall()
        while cur.nextset():
            pass
    print("PASS: legacy migration, repeat, checksums, old accounts/loans, storage constraints and overdue days")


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


def rollback(instance):
    with instance.root() as conn, conn.cursor() as cur:
        cur.execute("CALL sp_reserve(1,2)")
        reservation = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM loans")
        loans = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM audit_logs")
        audit = cur.fetchone()[0]
        cur.execute("""CREATE TRIGGER test_fail_fulfill BEFORE UPDATE ON reservations FOR EACH ROW
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='test_rollback_after_loan_insert'""")
        try:
            with instance.app() as app, app.cursor() as app_cur:
                expect_mysql(app_cur, "CALL sp_borrow(2,1)", 1644)
            cur.execute("SELECT COUNT(*) FROM loans")
            assert cur.fetchone()[0] == loans
            cur.execute("SELECT COUNT(*) FROM audit_logs")
            assert cur.fetchone()[0] == audit
            cur.execute("SELECT status FROM reservations WHERE id=%s", (reservation,))
            assert cur.fetchone()[0] == "waiting"
        finally:
            cur.execute("DROP TRIGGER test_fail_fulfill")
        cur.execute("CALL sp_cancel_reservation(%s,2,FALSE)", (reservation,))
    print("PASS: injected failure rolls back the loan, audit and hold together")


def lock_checks(instance):
    from backend.database import retry_transaction

    owner = create_engine(URL.create("mysql+pymysql", username="root", password=instance.password,
                                        host="127.0.0.1", port=instance.port, database="library"))
    try:
        with owner.begin() as conn:
            conn.exec_driver_sql("CREATE TABLE test_locks (id INT PRIMARY KEY, touches INT) ENGINE=InnoDB")
            conn.exec_driver_sql("INSERT INTO test_locks VALUES (1,0),(2,0)")
        barrier = Barrier(2, timeout=15)

        def rival(first):
            attempts = 0

            def increment():
                nonlocal attempts
                attempts += 1
                with owner.begin() as conn:
                    conn.exec_driver_sql("UPDATE test_locks SET touches=touches+1 WHERE id=%s", (first,))
                    if attempts == 1:
                        barrier.wait()
                    conn.exec_driver_sql("UPDATE test_locks SET touches=touches+1 WHERE id=%s", (3 - first,))
            retry_transaction(increment)
            return attempts

        with ThreadPoolExecutor(max_workers=2) as executor:
            assert sorted(executor.map(rival, (1, 2))) == [1, 2]
        with owner.begin() as lock:
            assert list(lock.exec_driver_sql("SELECT touches FROM test_locks ORDER BY id").scalars()) == [2, 2]
            lock.exec_driver_sql("SELECT id FROM test_locks WHERE id=1 FOR UPDATE").close()
            attempts = 0

            def wait_on_lock():
                nonlocal attempts
                attempts += 1
                with owner.begin() as conn:
                    conn.exec_driver_sql("SET SESSION innodb_lock_wait_timeout=1")
                    try:
                        conn.exec_driver_sql("UPDATE test_locks SET touches=5 WHERE id=1")
                    finally:
                        conn.exec_driver_sql("SET SESSION innodb_lock_wait_timeout=DEFAULT")

            try:
                retry_transaction(wait_on_lock, attempts=2)
            except DBAPIError as exc:
                assert exc.orig.args[0] == 1205 and attempts == 2
            else:
                raise AssertionError("The lock timeout retry limit was ignored")
        isolation_checks(instance)
    finally:
        owner.dispose()
    print("PASS: InnoDB deadlock retry, timeout retry limit, and four isolation levels")


def isolation_checks(instance):
    for level, sees_update in (("READ COMMITTED", True), ("REPEATABLE READ", False)):
        with instance.root(autocommit=False) as reader, reader.cursor() as read, instance.root() as writer, writer.cursor() as write:
            read.execute(f"SET TRANSACTION ISOLATION LEVEL {level}")
            read.execute("SELECT touches FROM test_locks WHERE id=1")
            before = read.fetchone()[0]
            write.execute("UPDATE test_locks SET touches=touches+1 WHERE id=1")
            read.execute("SELECT touches FROM test_locks WHERE id=1")
            assert read.fetchone()[0] == before + int(sees_update)
            reader.rollback()
    with instance.root(autocommit=False) as writer, writer.cursor() as write, instance.root(autocommit=False) as reader, reader.cursor() as read:
        write.execute("UPDATE test_locks SET touches=99 WHERE id=1")
        read.execute("SET TRANSACTION ISOLATION LEVEL READ UNCOMMITTED")
        read.execute("SELECT touches FROM test_locks WHERE id=1")
        assert read.fetchone()[0] == 99
        writer.rollback()
        read.execute("SELECT touches FROM test_locks WHERE id=1")
        assert read.fetchone()[0] != 99
    with instance.root(autocommit=False) as reader, reader.cursor() as read, instance.root() as writer, writer.cursor() as write:
        read.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
        read.execute("SELECT touches FROM test_locks WHERE id=1")
        read.fetchall()
        write.execute("SET SESSION innodb_lock_wait_timeout=1")
        expect_mysql(write, "UPDATE test_locks SET touches=5 WHERE id=1", 1205)


def recovery(instance):
    directory = instance.data.parent / "backup"
    snapshot(instance.port, instance.password, directory)
    tables = ("users", "categories", "books", "book_copies", "borrowing_rules", "loans", "reservations",
              "audit_logs", "schema_migrations")

    def database_rows(db):
        result = {}
        with db.root() as conn, conn.cursor() as cur:
            for table in tables:
                cur.execute(f"SELECT * FROM {table} ORDER BY 1")
                result[table] = cur.fetchall()
        return result

    original = database_rows(instance)
    with instance.root() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO categories(name) VALUES ('时间点恢复校验')")
        cur.execute("FLUSH BINARY LOGS")
        cur.execute("INSERT INTO categories(name) VALUES ('时间点第二个日志')")
        stop = coordinate(conn)
        recovered = database_rows(instance)
        cur.execute("DELETE FROM categories WHERE name='时间点恢复校验'")
        cur.execute("INSERT INTO categories(name) VALUES ('恢复点之后')")
        assert len(archive(conn, directory)) >= 2
    with isolated(binlog=False) as restored:
        restore(restored, directory)
        assert database_rows(restored) == original
    with isolated(binlog=False) as restored:
        restore(restored, directory, stop)
        assert database_rows(restored) == recovered
        restored.upgrade(demo=False)
        with restored.app() as conn, conn.cursor() as cur:
            cur.execute("SELECT COUNT(*) FROM v_current_loans")
            assert cur.fetchone()[0] == 0
            cur.execute("CALL sp_borrow(2,1)")
            assert cur.fetchone()[0] > 0
    print("PASS: complete logical restore, multi-file PITR, data equality, restored routines/views")
