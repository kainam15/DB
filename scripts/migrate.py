"""Apply the project's ordered MySQL scripts on a single maintenance connection."""

from contextlib import contextmanager
import hashlib
import re
from pathlib import Path


DATABASE = Path(__file__).resolve().parents[1] / "database"
BASE_TABLES = {
    "users": {"id", "username", "name", "password_hash", "role"},
    "categories": {"id", "name"},
    "books": {"id", "isbn", "title", "author", "publisher", "category_id"},
    "book_copies": {"id", "book_id", "barcode", "location"},
    "borrowing_rules": {"id", "max_books", "loan_days"},
    "loans": {"id", "user_id", "copy_id", "borrowed_at", "due_at", "returned_at", "active_copy_id"},
}
BASE_KEYS = {("books", "category_id", "categories", "id"),
             ("book_copies", "book_id", "books", "id"),
             ("loans", "user_id", "users", "id"), ("loans", "copy_id", "book_copies", "id")}
BASE_UNIQUES = {("users", "username"), ("categories", "name"), ("books", "isbn"),
                ("book_copies", "barcode"), ("loans", "active_copy_id")}


def statements(source):
    """Scripts put one statement terminator at the end of a line."""
    delimiter = ";"
    lines = []
    for line in source.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("--"):
            continue
        if stripped.upper().startswith("DELIMITER ") and not lines:
            delimiter = stripped.split()[1]
            continue
        if stripped.endswith(delimiter):
            lines.append(line.rstrip()[:-len(delimiter)])
            yield "\n".join(lines)
            lines.clear()
        else:
            lines.append(line)
    if lines:
        raise ValueError("Unterminated SQL statement")


def validate_baseline(cursor):
    cursor.execute("""SELECT c.TABLE_NAME, c.COLUMN_NAME FROM information_schema.COLUMNS c
        JOIN information_schema.TABLES t USING (TABLE_SCHEMA, TABLE_NAME)
        WHERE c.TABLE_SCHEMA=DATABASE() AND t.ENGINE='InnoDB'""")
    columns = set(cursor.fetchall())
    if not all((table, col) in columns for table, cols in BASE_TABLES.items() for col in cols):
        raise RuntimeError("The database is missing tables or columns from 01-schema.sql.")
    cursor.execute("""SELECT TABLE_NAME, COLUMN_NAME, REFERENCED_TABLE_NAME, REFERENCED_COLUMN_NAME
        FROM information_schema.KEY_COLUMN_USAGE WHERE TABLE_SCHEMA=DATABASE()
        AND REFERENCED_TABLE_SCHEMA=DATABASE()""")
    foreign_keys = set(cursor.fetchall())
    cursor.execute("""SELECT TABLE_NAME, MIN(COLUMN_NAME) FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA=DATABASE() AND NON_UNIQUE=0 GROUP BY TABLE_NAME, INDEX_NAME
        HAVING COUNT(*)=1""")
    unique_columns = set(cursor.fetchall())
    cursor.execute("""SELECT TABLE_NAME, MIN(COLUMN_NAME) FROM information_schema.STATISTICS
        WHERE TABLE_SCHEMA=DATABASE() AND INDEX_NAME='PRIMARY' GROUP BY TABLE_NAME HAVING COUNT(*)=1""")
    primary_keys = set(cursor.fetchall())
    if (not BASE_KEYS <= foreign_keys or not BASE_UNIQUES <= unique_columns
            or not {(table, "id") for table in BASE_TABLES} <= primary_keys):
        raise RuntimeError("Missing foreign or unique keys from 01-schema.sql.")
    cursor.execute("""SELECT EXTRA,GENERATION_EXPRESSION FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA=DATABASE() AND TABLE_NAME='loans' AND COLUMN_NAME='active_copy_id'""")
    extra, expression = cursor.fetchone()
    expression = re.sub(r"[`\s()]", "", expression.lower())
    if extra != "STORED GENERATED" or expression != "casewhenreturned_atisnullthencopy_idelsenullend":
        raise RuntimeError("The active_copy_id generated column differs from 01-schema.sql.")
    cursor.execute("""SELECT COUNT(*) FROM borrowing_rules
        WHERE id=1 AND max_books BETWEEN 1 AND 100 AND loan_days BETWEEN 1 AND 365""")
    if cursor.fetchone()[0] != 1:
        raise RuntimeError("Borrowing rules must contain id=1, max_books 1–100, loan_days 1–365.")
    for table, required in {
        "users": ("username", "name"), "categories": ("name",),
        "books": ("isbn", "title", "author"), "book_copies": ("barcode", "location"),
    }.items():
        condition = " OR ".join(f"NOT REGEXP_LIKE({col}, '[^[:space:]]')" for col in required)
        cursor.execute(f"SELECT id FROM {table} WHERE {condition} ORDER BY id LIMIT 1")
        invalid = cursor.fetchone()
        if invalid:
            raise RuntimeError(f"Blank required field in {table}, id={invalid[0]}.")


@contextmanager
def maintenance_lock(cursor):
    cursor.execute("SELECT GET_LOCK(CONCAT('library-migrate:', DATABASE()), 10)")
    if cursor.fetchone()[0] != 1:
        raise RuntimeError("Could not acquire migration lock.")
    try:
        yield
    finally:
        if cursor.connection.open:
            cursor.execute("SELECT RELEASE_LOCK(CONCAT('library-migrate:', DATABASE()))")


def migrate(conn, *, before_upgrade=None):
    """conn uses autocommit and is connected to the target schema as its owner."""
    paths = sorted((DATABASE / "migrations").glob("*.sql"))
    versions = [("000", DATABASE / "01-schema.sql")]
    for path in paths:
        match = re.fullmatch(r"([0-9]{3})_[a-z_]+\.sql", path.name)
        if not match or match[1] != f"{len(versions):03}":
            raise RuntimeError(f"Unexpected migration filename or sequence: {path.name}")
        versions.append((match[1], path))
    with conn.cursor() as cur, maintenance_lock(cur):
        cur.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
            version CHAR(3) PRIMARY KEY,
            checksum CHAR(64) NOT NULL,
            applied_at DATETIME NULL
        ) ENGINE=InnoDB""")
        cur.execute("SELECT version, checksum, applied_at FROM schema_migrations ORDER BY version")
        history = cur.fetchall()
        if [row[0] for row in history] != [version for version, _ in versions[:len(history)]]:
            raise RuntimeError("Migration history does not match the local version sequence.")
        for version, path in versions:
            source = path.read_text(encoding="utf-8")
            checksum = hashlib.sha256(source.encode("utf-8")).hexdigest()
            if int(version) < len(history):
                _, saved_checksum, applied = history[int(version)]
                if applied is None:
                    raise RuntimeError(f"Migration {version} was interrupted. Inspect the schema or restore a backup.")
                if checksum != saved_checksum:
                    raise RuntimeError(f"Migration {version} checksum changed.")
                continue
            if version == "000":
                validate_baseline(cur)
            pending = list(statements(source)) if version != "000" else []
            if before_upgrade is not None:
                before_upgrade()
                before_upgrade = None
            cur.execute("INSERT INTO schema_migrations(version, checksum) VALUES (%s,%s)", (version, checksum))
            for number, statement in enumerate(pending, start=1):
                try:
                    cur.execute(statement)
                except Exception as exc:
                    raise RuntimeError(f"Migration {path.name}, statement {number} failed: {exc}") from exc
            cur.execute("UPDATE schema_migrations SET applied_at=CURRENT_TIMESTAMP WHERE version=%s", (version,))
