"""Windows-only local development launcher. Run through start.cmd."""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
import urllib.request

import pymysql

from scripts.backup import snapshot, stamp
from scripts.migrate import DATABASE, migrate
from scripts.mysql_local import connect, free_port, import_sql, init_server, start_server, stop_server, wait_for_db
from scripts.provision import APP_USER, bootstrap_admin, demo_password, provision_roles, seed_demo_accounts

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / ".local"
DATA = LOCAL / "mysql"
PASSWORD = LOCAL / "mysql-root-password"
APP_PASSWORD = LOCAL / "mysql-app-password"
READY = LOCAL / "mysql-ready"
LOGS = ROOT / "logs"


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
    parser.add_argument("--db-port", type=int, default=os.getenv("LIBRARY_DB_PORT", "3308"))
    parser.add_argument("--check", action="store_true", help="Start, verify and stop the local stack")
    args = parser.parse_args()
    if args.import_sql and (READY.exists() or DATA.exists()):
        raise RuntimeError("Refusing to import over an existing database.")
    if DATA.exists() and not READY.exists():
        raise RuntimeError("Incomplete MySQL initialization in .local/mysql; inspect logs and recover before retrying.")
    LOCAL.mkdir(exist_ok=True)
    LOGS.mkdir(exist_ok=True)
    free_port(args.db_port)
    if not args.init_only:
        free_port(args.backend_port)
        free_port(args.frontend_port)
        if not (ROOT / "frontend/node_modules/vite/bin/vite.js").is_file():
            raise RuntimeError("Frontend dependencies missing; run setup.cmd.")
    fresh = not DATA.exists()
    demo = os.getenv("DEMO_SEED", "1") == "1"
    db = backend = frontend = None
    root_password = ""
    group = subprocess.CREATE_NEW_PROCESS_GROUP
    with (LOGS / "mysql.log").open("ab") as db_log, \
         (LOGS / "backend.log").open("ab") as backend_log, \
         (LOGS / "frontend.log").open("ab") as frontend_log:
        try:
            if fresh:
                init_server(DATA, db_log)
            else:
                root_password = PASSWORD.read_text(encoding="ascii").strip()
            db = start_server(DATA, args.db_port, db_log)
            wait_for_db(db, args.db_port, root_password, DATA)
            if fresh:
                new_password = secrets.token_hex(32)
                PASSWORD.write_text(new_password, encoding="ascii")
                with connect(args.db_port, "") as conn, conn.cursor() as cur:
                    cur.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (new_password,))
                    root_password = new_password
                    cur.execute("CREATE DATABASE IF NOT EXISTS library CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
                if args.import_sql:
                    import_sql(args.db_port, root_password, args.import_sql)
                else:
                    import_sql(args.db_port, root_password, DATABASE / "01-schema.sql")
                    if demo:
                        import_sql(args.db_port, root_password, DATABASE / "02-seed.sql")
                    else:
                        with connect(args.db_port, root_password, database="library") as conn, conn.cursor() as cur:
                            cur.execute("INSERT INTO borrowing_rules(id,max_books,loan_days) VALUES (1,5,30)")
            if not APP_PASSWORD.exists():
                APP_PASSWORD.write_text(secrets.token_hex(32), encoding="ascii")
            app_password = APP_PASSWORD.read_text(encoding="ascii").strip()
            with connect(args.db_port, root_password, database="library") as conn:
                def backup_before_migration():
                    target = LOCAL / "backups" / f"pre-migration-{stamp()}"
                    snapshot(args.db_port, root_password, target)
                    print(f"Pre-migration backup: {target}", flush=True)

                migrate(conn, before_upgrade=None if fresh else backup_before_migration)
                provision_roles(conn, app_password, os.getenv("LIBRARY_LAB_PASSWORD", "library_demo"))
                bootstrap_admin(conn)
                if demo:
                    seed_demo_accounts(conn)
            if fresh:
                READY.touch()
            print(f"Native MySQL ready: 127.0.0.1:{args.db_port}", flush=True)
            if args.init_only:
                return
            env = dict(os.environ, DATABASE_URL=f"mysql+pymysql://{APP_USER}:{app_password}@127.0.0.1:{args.db_port}/library?charset=utf8mb4",
                       API_TARGET=f"http://127.0.0.1:{args.backend_port}", PYTHONUTF8="1",
                       VITE_SHOW_DEMO="1" if demo and demo_password() == "demo1234" else "0")
            env.pop("LIBRARY_ADMIN_PASSWORD", None)
            env.pop("LIBRARY_LAB_PASSWORD", None)
            env.pop("DEMO_PASSWORD", None)
            backend = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app:app",
                                        "--host", "127.0.0.1", "--port", str(args.backend_port), "--reload"],
                                       cwd=ROOT, env=env, stdout=backend_log, stderr=subprocess.STDOUT, creationflags=group)
            frontend = subprocess.Popen(["node.exe", "node_modules/vite/bin/vite.js", "--host", "127.0.0.1",
                                         "--port", str(args.frontend_port), "--strictPort"],
                                        cwd=ROOT / "frontend", env={k: v for k, v in env.items()
                                            if k not in {"DATABASE_URL", "SESSION_SECRET"}}, stdout=frontend_log,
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
                if not demo:
                    print("Frontend and API health checks passed (demo seed disabled).", flush=True)
                    return
                request = urllib.request.Request(url + "/api/login",
                    data=json.dumps({"username": "admin", "password": demo_password()}).encode(),
                    headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(request, timeout=10) as response:
                    token = json.load(response)["token"]
                request = urllib.request.Request(url + "/api/books",
                    headers={"Authorization": f"Bearer {token}"})
                with urllib.request.urlopen(request, timeout=5) as response:
                    books = json.load(response)
                with connect(args.db_port, root_password, database="library") as conn, conn.cursor() as cur:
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
            stop_server(db, args.db_port, root_password, DATA)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Stopped.")
    except (RuntimeError, OSError, subprocess.SubprocessError, pymysql.MySQLError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
