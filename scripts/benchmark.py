"""Measure bibliography search plans on deterministic, disposable MySQL data."""

import argparse
from datetime import datetime
import json
import math
from pathlib import Path
import platform
import statistics
import time

from backend.search import build_book_search_query
from scripts.disposable_db import ROOT, isolated


def generate(cur, size):
    cur.execute("CREATE TABLE books LIKE library.books")
    cur.execute("CREATE TABLE digits(n TINYINT PRIMARY KEY)")
    cur.execute("INSERT INTO digits VALUES (0),(1),(2),(3),(4),(5),(6),(7),(8),(9)")
    started = time.perf_counter()
    for offset in range(0, size, 10000):
        cur.execute("""INSERT INTO books(id,isbn,title,author,category_id)
            SELECT id,CONCAT('978',LPAD(id,10,'0')),
                IF(id=%s, '索引基准研究', CONCAT('课程专题',LPAD(MOD(id,50),3,'0'),' 卷',id)),
                IF(id=%s, '索引基准编者', CONCAT('研究员',LPAD(MOD(id,37),3,'0'))),1
            FROM (SELECT %s+1+d.n+10*c.n+100*b.n+1000*a.n AS id
                  FROM digits a CROSS JOIN digits b CROSS JOIN digits c CROSS JOIN digits d) numbered
            WHERE id<=%s ORDER BY id""", (size - 1, size, offset, size))
    load_seconds = time.perf_counter() - started
    build_times = {}
    for label, sql in (
        ("composite", "ALTER TABLE books ADD INDEX idx_title_author(title,author)"),
        ("fulltext", "ALTER TABLE books ADD FULLTEXT INDEX ft_books_title_author(title,author) WITH PARSER ngram"),
    ):
        started = time.perf_counter()
        cur.execute(sql)
        build_times[label] = time.perf_counter() - started
    cur.execute("ANALYZE TABLE books")
    cur.fetchall()
    cur.execute("SELECT COUNT(*) FROM books")
    assert cur.fetchone()[0] == size
    return load_seconds, build_times


def cases(size):
    for mode in ("contains", "prefix", "fulltext"):
        sql, bind = build_book_search_query("索引基准", mode)
        yield mode, sql.replace(":q", "%(q)s"), bind, (size - 1, size)
    isbn = f"978{size:010d}"
    for mode in ("contains", "isbn"):
        sql, bind = build_book_search_query(isbn, mode)
        yield f"{mode}_isbn", sql.replace(":q", "%(q)s"), bind, (size,)
    for name, index in (("single", "idx_title"), ("composite", "idx_title_author")):
        sql = f"""SELECT id FROM books FORCE INDEX ({index})
            WHERE title LIKE %(title)s AND author=%(author)s"""
        yield name, sql, {"title": "课程专题010%", "author": "研究员010"}, None


def measure(cur, name, statement, bind, expected, thread, samples):
    # The outer SELECT gives each shape a stable ordering and query tag.
    statement = f"SELECT /* library_bench_{name} */ id FROM ({statement}) matches ORDER BY id LIMIT 20"
    cur.execute("EXPLAIN ANALYZE " + statement, bind)
    plan = cur.fetchone()[0]
    latencies = []
    for _ in range(samples):
        start = time.perf_counter_ns()
        cur.execute(statement, bind)
        ids = tuple(row[0] for row in cur.fetchall())
        latencies.append((time.perf_counter_ns() - start) / 1000000)
        if expected is not None:
            assert ids == expected, (name, ids, expected)
    cur.execute("""SELECT ROWS_EXAMINED,ROWS_SENT,TIMER_WAIT,NO_INDEX_USED
        FROM performance_schema.events_statements_history
        WHERE THREAD_ID=%s AND SQL_TEXT LIKE %s ORDER BY EVENT_ID DESC LIMIT 1""",
        (thread, f"SELECT /* library_bench_{name} */%"))
    counters = cur.fetchone()
    if counters is None:
        raise RuntimeError(f"performance_schema did not record {name}.")
    examined, sent, timer, no_index = counters
    return {"case": name, "median_ms": round(statistics.median(latencies), 3),
            "p95_ms": round(sorted(latencies)[math.ceil(samples * .95) - 1], 3),
            "rows_examined": examined, "rows_sent": sent, "last_server_ms": timer / 1e9,
            "no_index_used": bool(no_index), "ids": ids, "plan": plan}


def benchmark(sizes, samples):
    with isolated(binlog=False) as instance:
        instance.initialize(legacy=True, demo=False)
        with instance.root() as conn, conn.cursor() as cur:
            cur.execute("SELECT VERSION(),@@innodb_buffer_pool_size,@@ngram_token_size")
            version, buffer_pool, token_size = cur.fetchone()
            cur.execute("""UPDATE performance_schema.setup_consumers SET ENABLED='YES'
                WHERE NAME IN ('events_statements_current','events_statements_history')""")
            cur.execute("SELECT THREAD_ID FROM performance_schema.threads WHERE PROCESSLIST_ID=CONNECTION_ID()")
            thread = cur.fetchone()[0]
            result = {"engine": version, "platform": platform.platform(), "buffer_pool_bytes": buffer_pool,
                      "ngram_token_size": token_size, "samples": samples, "runs": []}
            for size in sizes:
                cur.execute(f"CREATE DATABASE bench_{size} CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci")
                cur.execute(f"USE bench_{size}")
                load_seconds, build_times = generate(cur, size)
                records = [measure(cur, *case, thread, samples) for case in cases(size)]
                assert records[-2]["ids"] == records[-1]["ids"]
                result["runs"].append({"size": size, "load_seconds": load_seconds,
                                        "index_seconds": build_times, "queries": records})
                cur.execute("DROP TABLE digits")
                print(f"PASS: {size:,} books, {len(records)} search plans", flush=True)
    return result


def render(report):
    lines = ["# 图书搜索 Benchmark", "", f"MySQL {report['engine']}，{report['platform']}。"
             f"InnoDB 缓冲池 {report['buffer_pool_bytes'] // (1024 ** 2)} MiB，"
             f"ngram 大小 {report['ngram_token_size']}，每个查询预热后执行 {report['samples']} 次。", "",
             "| 书目数 | 查询 | 中位数 ms | P95 ms | 检查行数 | 返回行数 |",
             "| ---: | --- | ---: | ---: | ---: | ---: |"]
    for run in report["runs"]:
        for item in run["queries"]:
            lines.append(f"| {run['size']:,} | {item['case']} | {item['median_ms']:.3f} | {item['p95_ms']:.3f} | "
                         f"{item['rows_examined']:,} | {item['rows_sent']:,} |")
    lines.extend(["", "| 书目数 | 导入秒数 | 联合索引秒数 | 全文索引秒数 |", "| ---: | ---: | ---: | ---: |"])
    for run in report["runs"]:
        lines.append(f"| {run['size']:,} | {run['load_seconds']:.2f} | {run['index_seconds']['composite']:.2f} | "
                     f"{run['index_seconds']['fulltext']:.2f} |")
    lines.extend(["", "检查行数取自当前会话的 `performance_schema.events_statements_history`。"
                  "完整 `EXPLAIN ANALYZE`、服务端耗时和命中 ID 在同批 JSON 报告中。", ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rows", type=int, nargs="+", default=[1000, 10000, 100000, 1000000])
    parser.add_argument("--samples", type=int, default=9)
    parser.add_argument("--output", type=Path, default=ROOT / "logs/benchmark" / datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    args = parser.parse_args()
    if any(not 1000 <= size <= 1000000 for size in args.rows) or not 3 <= args.samples <= 100:
        parser.error("each scale must be 1,000–1,000,000; samples must be 3–100")
    args.output.mkdir(parents=True)
    report = benchmark(sorted(set(args.rows)), args.samples)
    (args.output / "benchmark.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output / "benchmark.md").write_text(render(report), encoding="utf-8")
    print(f"Reports: {args.output}")


if __name__ == "__main__":
    main()
