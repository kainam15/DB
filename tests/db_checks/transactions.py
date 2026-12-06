from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from sqlalchemy import URL, create_engine
from sqlalchemy.exc import DBAPIError

from . import expect_mysql, application_services


def run(instance):
    rollback(instance)
    lock_checks(instance)


def rollback(instance):
    with application_services(instance) as service, instance.root() as conn, conn.cursor() as cur:
        reservation = service.reserve(1, 2)["id"]
        cur.execute("SELECT COUNT(*) FROM loans")
        loans = cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM audit_logs")
        audit = cur.fetchone()[0]
        # 测试专用故障注入：在借阅和其审计已写入后，让预约兑现失败。
        cur.execute("""CREATE TRIGGER test_fail_fulfill BEFORE UPDATE ON reservations FOR EACH ROW
            SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='test_rollback_after_loan_insert'""")
        try:
            try:
                service.borrow(2, 1, 1)
            except DBAPIError as exc:
                assert exc.orig.args[0] == 1644
            else:
                raise AssertionError("Injected failure was ignored")
            cur.execute("SELECT COUNT(*) FROM loans")
            assert cur.fetchone()[0] == loans
            cur.execute("SELECT COUNT(*) FROM audit_logs")
            assert cur.fetchone()[0] == audit
            cur.execute("SELECT status FROM reservations WHERE id=%s", (reservation,))
            assert cur.fetchone()[0] == "waiting"
        finally:
            cur.execute("DROP TRIGGER test_fail_fulfill")
        service.cancel(reservation, 2, False)
    print("PASS: injected failure rolls back application loan, audit and hold together")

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
