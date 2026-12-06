"""更新正在运行的本地 MySQL 实例中的一个视图。"""

import argparse
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

import pymysql

from scripts.local import DATA, LOCAL, PASSWORD
from scripts.migrate import DATABASE, maintenance_lock, statements
from scripts.mysql_local import check_instance, connect


OBJECTS = DATABASE / "objects"
DIRECTORIES = {"view": "views"}


def object_path(kind, name):
    if kind not in DIRECTORIES or not re.fullmatch(r"[a-z][a-z0-9_]*", name):
        raise ValueError("请选择项目目录中的对象类型和名称。")
    return OBJECTS / DIRECTORIES[kind] / f"{name}.sql"


def read_definition(path, kind, name):
    prefix = "OR REPLACE SQL SECURITY DEFINER VIEW"
    commands = list(statements(path.read_text(encoding="utf-8")))
    if (len(commands) != 2 or commands[0].upper() != "SET NAMES UTF8MB4"
            or not re.match(rf"CREATE\s+{prefix}\s+{name}\b", commands[1], re.IGNORECASE)):
        raise ValueError(f"{path.name} 必须包含 SET NAMES utf8mb4 及所选对象的一条 CREATE 定义。")
    return commands[1]


def save_definition(directory, kind, name, definition):
    directory.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", delete=False, dir=directory,
                            prefix=f"{name}-", suffix=".sql") as backup:
        backup.write("SET NAMES utf8mb4;\n\n")
        backup.write(re.sub(r"^CREATE\b", "CREATE OR REPLACE", definition) + ";\n")
        return Path(backup.name)


def refresh_object(conn, kind, name, backup_dir):
    path = object_path(kind, name)
    create = read_definition(path, kind, name)
    with conn.cursor() as cursor, maintenance_lock(cursor):
        cursor.execute("SELECT version FROM schema_migrations WHERE applied_at IS NULL LIMIT 1")
        if cursor.fetchone():
            raise RuntimeError("检测到未完成的迁移，请先检查数据库迁移状态。")
        cursor.execute("SET NAMES utf8mb4")
        cursor.execute("SET SESSION lock_wait_timeout = 5")
        cursor.execute(f"SHOW CREATE {kind.upper()} {name}")
        previous = cursor.fetchone()
        backup = save_definition(backup_dir, kind, name, previous[1])
        # CREATE OR REPLACE VIEW 是单条 DDL，语句失败时 MySQL 保留旧视图。
        cursor.execute(create)
    return backup


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=DIRECTORIES)
    parser.add_argument("name", help="对象名，与数据库对象目录中的文件名一致")
    parser.add_argument("--db-port", type=int, default=os.getenv("LIBRARY_DB_PORT", "3308"))
    args = parser.parse_args()

    try:
        with connect(args.db_port, PASSWORD.read_text(encoding="ascii").strip(), database="library") as conn:
            with conn.cursor() as cursor:
                check_instance(cursor, DATA)
            backup = refresh_object(conn, args.kind, args.name, LOCAL / "object-backups")
    except (OSError, ValueError, RuntimeError, pymysql.MySQLError) as exc:
        print(f"数据库对象更新失败：{exc}", file=sys.stderr)
        return 1
    print(f"已更新 {args.kind} {args.name}。原定义备份：{backup}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
