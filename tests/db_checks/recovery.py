from scripts.backup import archive, coordinate, restore, snapshot
from scripts.disposable_db import isolated
from . import application_services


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
        with application_services(restored) as service:
            assert service.borrow(2, 1, 1)["id"] > 0
    print("PASS: complete logical restore, multi-file PITR, data equality, restored data and application service")
