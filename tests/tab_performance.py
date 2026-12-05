"""在独立 MySQL 实例和无头 Chrome 中测量生产构建的标签页切换。"""

import argparse
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from threading import Thread
import time
from urllib.request import Request, urlopen

import uvicorn
from starlette.staticfiles import StaticFiles


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.disposable_db import isolated
from scripts.provision import APP_USER
from scripts.seed_demo_data import seed


@contextmanager
def serve(instance, dist, source):
    os.environ["DATABASE_URL"] = (f"mysql+pymysql://{APP_USER}:{instance.app_password}"
                                  f"@127.0.0.1:{instance.port}/library?charset=utf8mb4")
    os.environ["SESSION_SECRET"] = "tab-benchmark-only"
    sys.path.insert(0, str(source))
    from backend.app import app
    from backend.database import engine
    from sqlalchemy import event

    peak_connections = {"checked_out": 0, "overflow": 0}

    @event.listens_for(engine, "checkout")
    def track_pool(*_):
        peak_connections["checked_out"] = max(peak_connections["checked_out"], engine.pool.checkedout())
        peak_connections["overflow"] = max(peak_connections["overflow"], engine.pool.overflow())

    app.mount("/", StaticFiles(directory=dist, html=True))
    server = uvicorn.Server(uvicorn.Config(app, log_level="warning"))
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        thread = Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                if not thread.is_alive():
                    raise RuntimeError("测试 API 启动失败")
                time.sleep(0.05)
            else:
                raise RuntimeError("测试 API 启动超时")
            yield f"http://127.0.0.1:{port}", engine, peak_connections
        finally:
            server.should_exit = True
            thread.join(timeout=15)
            engine.dispose()


def explain_lists(instance, base, engine):
    from sqlalchemy import event

    with urlopen(Request(base + "/api/login", data=b'{"username":"admin","password":"demo1234"}',
                         headers={"Content-Type": "application/json"}), timeout=30) as response:
        token = json.load(response)["token"]

    samples = []

    def capture(conn, cursor, statement, params, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            samples.append((statement, params))

    paths = (
        "/books?page=1&size=20", "/loans?status=current&page=1&size=20",
        "/readers?page=1&size=20", "/readers?q=student&page=1&size=20&include_total=false",
        "/copies?status=available&page=1&size=20&include_total=false",
        "/copies?status=available&q=B001&page=1&size=20&include_total=false",
        "/copies?book_id=1&page=1&size=20", "/reservations?status=waiting&page=1&size=20",
        "/audit-logs?page=1&size=20", "/stats", "/rules", "/categories",
    )
    results = {}
    event.listen(engine, "before_cursor_execute", capture)
    try:
        with instance.root() as conn, conn.cursor() as cur:
            for path in paths:
                samples.clear()
                start = time.perf_counter()
                with urlopen(Request(base + "/api" + path, headers={"Authorization": f"Bearer {token}"}),
                             timeout=30) as response:
                    payload = response.read()
                elapsed = (time.perf_counter() - start) * 1000
                plans = []
                for statement, params in samples:
                    cur.execute("EXPLAIN ANALYZE " + statement, params)
                    plans.append({"sql": statement, "plan": cur.fetchone()[0]})
                results[path] = {"ms": elapsed, "bytes": len(payload), "selects": len(plans), "plans": plans}
    finally:
        event.remove(engine, "before_cursor_execute", capture)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dist", type=Path, default=ROOT / "frontend/dist")
    parser.add_argument("--source", type=Path, default=ROOT, help="可指定旧版后端源码目录，用于对比")
    parser.add_argument("--rows", type=int, nargs="+", default=[100, 1000, 10000])
    parser.add_argument("--verify", action="store_true", help="测量后验证缓存和借还界面")
    args = parser.parse_args()
    if not (args.dist / "index.html").is_file():
        parser.error("请先构建前端，或者通过 --dist 指定构建目录")
    if not (args.source / "backend/app.py").is_file():
        parser.error("--source 需指向包含 backend/app.py 的代码目录")
    if args.rows != sorted(set(args.rows)) or not all(100 <= size <= 10000 for size in args.rows):
        parser.error("--rows 必须按升序给出互不相同的 100 到 10000 之间的规模")

    report_dir = ROOT / "logs/benchmark" / datetime.now().strftime("tabs-%Y%m%d-%H%M%S-%f")
    report_dir.mkdir(parents=True)
    print(report_dir, flush=True)
    os.environ["DEMO_PASSWORD"] = "demo1234"
    with isolated() as instance:
        instance.initialize()
        with serve(instance, args.dist.resolve(), args.source.resolve()) as (base, engine, peak_connections):
            for size in args.rows:
                targets = {table: size for table in ("books", "book_copies", "users", "loans", "reservations", "audit_logs")}
                with instance.root(autocommit=False) as conn:
                    seed(conn, targets | {"categories": 20})
                peak_connections.update(checked_out=0, overflow=0)
                subprocess.run(["node", str(ROOT / "tests/tab_browser.mjs"), base, str(size), str(report_dir)], check=True)
                database = {"queries": explain_lists(instance, base, engine), "peak": peak_connections}
                (report_dir / f"sql-{size}.json").write_text(json.dumps(database, ensure_ascii=False, indent=2),
                                                            encoding="utf-8")
            if args.verify:
                subprocess.run(["node", str(ROOT / "tests/tab_browser.mjs"), base, str(args.rows[-1]), str(report_dir),
                                "--verify"], check=True)


if __name__ == "__main__":
    main()
