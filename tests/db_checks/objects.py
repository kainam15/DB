import re
from unittest.mock import patch

from pymysql import MySQLError

from scripts import db_objects
from scripts.migrate import statements



def run(instance):
    backup_dir = instance.data.parent / "object-backups"
    edited_objects = instance.data.parent / "edited-objects"
    with instance.root() as conn, conn.cursor() as cursor:
        check_catalog(cursor)
        before = all_rows(cursor)
        for kind, directory in db_objects.DIRECTORIES.items():
            for path in (db_objects.OBJECTS / directory).glob("*.sql"):
                assert db_objects.refresh_object(conn, kind, path.stem, backup_dir).is_file()

        # 模拟修改视图文件；无效 DDL 不应损坏现有定义。
        (edited_objects / "views").mkdir(parents=True, exist_ok=True)
        view = edited_objects / "views/v_copy_status.sql"
        view.write_text("""
SET NAMES utf8mb4;
CREATE OR REPLACE SQL SECURITY DEFINER VIEW v_copy_status AS
SELECT id, '已更新' AS demo_check
FROM book_copies;
""", encoding="utf-8")

        with patch.object(db_objects, "OBJECTS", edited_objects):
            db_objects.refresh_object(conn, "view", "v_copy_status", backup_dir)
            assert_current_definitions(instance)
            view.write_text(view.read_text(encoding="utf-8").replace("book_copies", "missing_table"), encoding="utf-8")
            try:
                db_objects.refresh_object(conn, "view", "v_copy_status", backup_dir)
            except MySQLError as exc:
                assert exc.args[0] == 1146
            else:
                raise AssertionError("Invalid view was accepted")
            assert_current_definitions(instance)

        db_objects.refresh_object(conn, "view", "v_copy_status", backup_dir)
        assert all_rows(cursor) == before
    with instance.app() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT barcode FROM v_copy_status WHERE id = 1")
        assert cursor.fetchone() == ("B001",)
    print("PASS: database object catalog (no routines/triggers), live view refresh, recovery and unchanged table data")


def check_catalog(cursor):
    for directory, query in {
        "tables": "SELECT table_name FROM information_schema.tables WHERE table_schema = DATABASE() AND table_type = 'BASE TABLE'",
        "views": "SELECT table_name FROM information_schema.views WHERE table_schema = DATABASE()",
        "functions": "SELECT routine_name FROM information_schema.routines WHERE routine_schema = DATABASE() AND routine_type = 'FUNCTION'",
        "procedures": "SELECT routine_name FROM information_schema.routines WHERE routine_schema = DATABASE() AND routine_type = 'PROCEDURE'",
        "triggers": "SELECT trigger_name FROM information_schema.triggers WHERE trigger_schema = DATABASE()",
    }.items():
        cursor.execute(query)
        paths = {path.stem: path for path in (db_objects.OBJECTS / directory).glob("*.sql")}
        assert set(paths) == {row[0] for row in cursor.fetchall()}, directory
        if directory == "tables":
            for name, path in paths.items():
                cursor.execute(f"SHOW CREATE TABLE {name}")
                live_sql = re.sub(r" AUTO_INCREMENT=\d+", "", cursor.fetchone()[1])
                assert list(statements(path.read_text(encoding="utf-8")))[-1] == live_sql, name


def all_rows(cursor):
    cursor.execute("SHOW FULL TABLES WHERE Table_type = 'BASE TABLE'")
    tables = {}
    for name, _ in cursor.fetchall():
        cursor.execute(f"SELECT * FROM {name} ORDER BY 1")
        tables[name] = cursor.fetchall()
    return tables


def assert_current_definitions(instance):
    with instance.app() as conn, conn.cursor() as cursor:
        cursor.execute("SELECT demo_check FROM v_copy_status WHERE id = 1")
        assert cursor.fetchone() == ("已更新",)
