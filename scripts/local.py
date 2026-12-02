"""Windows-only local development launcher. Run through start.cmd."""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

import pymysql

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
DATA = LOCAL / "mysql"
PASSWORD = LOCAL / "mysql-root-password"
READY = LOCAL / "mysql-ready"
LOGS = ROOT / "logs"
DB_PORT = 3308
DEMO_USER = "library"
DEMO_PASSWORD = "library_demo"


def mysql_bin():
    configured = os.environ.get("MYSQL_BIN")
    if configured:
        directory = Path(configured)
    elif shutil.which("mysqld"):
        directory = Path(shutil.which("mysqld")).parent
    else:
        directory = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "MySQL/MySQL Server 8.0/bin"
    for name in ("mysqld.exe", "mysql.exe"):
        if not (directory / name).is_file():
            raise RuntimeError("MySQL 8.0 not found. Install it or set MYSQL_BIN to its bin directory.")
    return directory


def connect(user, password, database=None):
    return pymysql.connect(host="127.0.0.1", port=DB_PORT, user=user,
                           password=password, database=database, charset="utf8mb4",
                           connect_timeout=2, autocommit=True)


def free_port(port):
    with socket.socket() as sock:
        if sock.connect_ex(("127.0.0.1", port)) == 0:
            raise RuntimeError(f"Port {port} is in use. Stop the previous project instance first.")


def wait_for_db(process, password):
    for _ in range(90):
        if process.poll() is not None:
            raise RuntimeError("MySQL exited; inspect logs/mysql.log.")
        try:
            with connect("root", password):
                return
        except pymysql.MySQLError:
            time.sleep(1)
    raise RuntimeError("MySQL did not become ready; inspect logs/mysql.log.")


def import_sql(binary, password, path):
    env = dict(os.environ, MYSQL_PWD=password)
    with path.open("rb") as source:
        subprocess.run([str(binary / "mysql.exe"), "--no-defaults", "--protocol=TCP",
                        "-h", "127.0.0.1", "-P", str(DB_PORT), "-u", "root",
                        "--default-character-set=utf8mb4"], stdin=source, env=env, check=True)


def stop_tree(process):
    if process and process.poll() is None:
        subprocess.run(["taskkill", "/PID", str(process.pid), "/T", "/F"],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        process.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--init-only", action="store_true")
    parser.add_argument("--import-sql", type=Path, help="Initial SQL backup, only for a new database")
    parser.add_argument("--backend-port", type=int, default=8000)
    parser.add_argument("--frontend-port", type=int, default=3000)
    parser.add_argument("--check", action="store_true", help="Start, verify and stop the local stack")
    args = parser.parse_args()
    if args.import_sql and (READY.exists() or DATA.exists()):
        raise RuntimeError("Refusing to import over an existing database.")
    if DATA.exists() and not READY.exists():
        raise RuntimeError("Incomplete MySQL initialization in .local/mysql; inspect logs and recover before retrying.")
    binary = mysql_bin()
    LOCAL.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)
    free_port(DB_PORT)
    if not args.init_only:
        free_port(args.backend_port)
        free_port(args.frontend_port)
        if not (ROOT / "frontend/node_modules/vite/bin/vite.js").is_file():
            raise RuntimeError("Frontend dependencies missing; run setup.cmd.")
    fresh = not DATA.exists()
    base = [str(binary / "mysqld.exe"), "--no-defaults",
            f"--basedir={binary.parent}", f"--datadir={DATA}"]
    db = backend = frontend = None
    root_password = ""
    group = subprocess.CREATE_NEW_PROCESS_GROUP
    with (LOGS / "mysql.log").open("ab") as db_log, \
         (LOGS / "backend.log").open("ab") as backend_log, \
         (LOGS / "frontend.log").open("ab") as frontend_log:
        try:
            if fresh:
                subprocess.run(base + ["--initialize-insecure", "--console"],
                               stdout=db_log, stderr=subprocess.STDOUT, check=True)
            else:
                root_password = PASSWORD.read_text(encoding="ascii").strip()
            db = subprocess.Popen(base + [f"--port={DB_PORT}", "--bind-address=127.0.0.1",
                                          "--mysqlx=OFF", "--skip-log-bin", "--console"],
                                  stdout=db_log, stderr=subprocess.STDOUT, creationflags=group)
            wait_for_db(db, root_password)
            if fresh:
                new_password = secrets.token_hex(32)
                PASSWORD.write_text(new_password, encoding="ascii")
                with connect("root", "") as conn, conn.cursor() as cur:
                    cur.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (new_password,))
                    root_password = new_password
                    cur.execute("CREATE DATABASE IF NOT EXISTS library CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
                    cur.execute("CREATE USER 'library'@'localhost' IDENTIFIED BY %s", (DEMO_PASSWORD,))
                    cur.execute("GRANT ALL PRIVILEGES ON library.* TO 'library'@'localhost'")
                paths = [args.import_sql] if args.import_sql else [
                    ROOT / "database/01-schema.sql", ROOT / "database/02-seed.sql"]
                for path in paths:
                    import_sql(binary, root_password, path)
                with connect(DEMO_USER, DEMO_PASSWORD, "library") as conn, conn.cursor() as cur:
                    cur.execute("SELECT COUNT(*) FROM borrowing_rules")
                    if cur.fetchone()[0] != 1:
                        raise RuntimeError("Database initialization is incomplete.")
                READY.touch()
            print(f"Native MySQL ready: 127.0.0.1:{DB_PORT}", flush=True)
            if args.init_only:
                return
            env = dict(os.environ, DATABASE_URL=f"mysql+pymysql://{DEMO_USER}:{DEMO_PASSWORD}@127.0.0.1:{DB_PORT}/library?charset=utf8mb4",
                       API_TARGET=f"http://127.0.0.1:{args.backend_port}", PYTHONUTF8="1")
            backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "app:app", "--app-dir", "backend",
                                        "--host", "127.0.0.1", "--port", str(args.backend_port), "--reload"],
                                       cwd=ROOT, env=env, stdout=backend_log, stderr=subprocess.STDOUT, creationflags=group)
            frontend = subprocess.Popen(["node.exe", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1",
                                         "--port", str(args.frontend_port), "--strictPort"],
                                        cwd=ROOT / "frontend", env=env, stdout=frontend_log,
                                        stderr=subprocess.STDOUT, creationflags=group)
            url = f"http://127.0.0.1:{args.frontend_port}"
            for _ in range(60):
                if backend.poll() is not None or frontend.poll() is not None:
                    raise RuntimeError("Application exited; inspect logs/backend.log and logs/frontend.log.")
                try:
                    with urllib.request.urlopen(url + "/api/health", timeout=2) as response:
                        if response.status == 200:
                            break
                except OSError:
                    time.sleep(1)
            else:
                raise RuntimeError("Application health check timed out.")
            print(f"Web: {url} | API: http://127.0.0.1:{args.backend_port}/docs", flush=True)
            print("Logs: logs/ | Ctrl+C stops this project.", flush=True)
            if args.check:
                with urllib.request.urlopen(url, timeout=5) as response:
                    if response.status != 200:
                        raise RuntimeError("Frontend check failed.")
                request = urllib.request.Request(url + "/api/login",
                    data=json.dumps({"username": "admin", "password": "demo1234"}).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=10) as response:
                    token = json.load(response)["token"]
                request = urllib.request.Request(url + "/api/books",
                    headers={"Authorization": f"Bearer {token}"})
                with urllib.request.urlopen(request, timeout=5) as response:
                    books = json.load(response)
                with connect(DEMO_USER, DEMO_PASSWORD, "library") as conn, conn.cursor() as cur:
                    counts = {}
                    for table in ("users", "categories", "books", "book_copies",
                                  "borrowing_rules", "loans", "v_current_loans"):
                        cur.execute(f"SELECT COUNT(*) FROM {table}")
                        counts[table] = cur.fetchone()[0]
                if len(books) != counts["books"]:
                    raise RuntimeError("Book API count does not match the database.")
                print("Local database row counts:", counts, flush=True)
                print("Frontend, login, book API and database view checks passed.", flush=True)
                return
            while all(p.poll() is None for p in (db, backend, frontend)):
                time.sleep(1)
            raise RuntimeError("A project process exited. Inspect logs/.")
        finally:
            stop_tree(frontend)
            stop_tree(backend)
            if db and db.poll() is None:
                try:
                    with connect("root", root_password) as conn, conn.cursor() as cur:
                        cur.execute("SHUTDOWN")
                except pymysql.MySQLError:
                    pass
                try:
                    db.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    raise RuntimeError("MySQL did not shut down; inspect logs/mysql.log. Do not delete its data.")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
    except (RuntimeError, OSError, subprocess.SubprocessError, pymysql.MySQLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
