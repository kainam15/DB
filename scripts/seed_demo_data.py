"""补齐本地演示数据库的批量测试数据，不删除或修改原有业务记录。"""
import argparse
from datetime import timedelta
import os
import random
from uuid import uuid4

from scripts.local import DATA, PASSWORD
from scripts.maintenance_audit import audit_insert_rows, audit_publisher_update
from scripts.mysql_local import check_instance, connect

TARGETS = {
    "categories": 20, "books": 10000, "book_copies": 30000,
    "users": 5000, "loans": 50000, "reservations": 2000,
    "audit_logs": 100000,
}
SUBJECTS = ("计算机", "文学", "数学", "物理", "化学", "生物", "历史",
            "地理", "经济", "管理", "法律", "艺术", "教育", "哲学", "医学",
            "工程", "语言", "心理", "社会学", "环境科学")
TOPICS = ("基础教程", "经典导读", "实践指南", "专题研究", "应用案例",
          "进阶教程", "实验方法", "理论与方法", "前沿探索")
SURNAMES = "赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦许何吕张"
GIVEN = ("子涵", "思远", "嘉宁", "明轩", "文博", "若琳", "亦辰", "晓彤")


def counts(cur):
    result = {}
    for table in TARGETS:
        cur.execute(f"SELECT COUNT(*) FROM {table}")
        result[table] = cur.fetchone()[0]
    return result


def batch(cur, sql, records):
    for start in range(0, len(records), 1000):
        cur.executemany(sql, records[start:start + 1000])


def select(cur, sql, args=None):
    cur.execute(sql, args)
    return cur.fetchall()


def seed(conn, targets=TARGETS):
    """一次事务补齐目标；失败时整体回滚，所有约束保持启用，显式写入本批审计。"""
    rng = random.Random(20261205)
    token = uuid4().hex[:8]
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT applied_at FROM schema_migrations WHERE version='005'")
            version = cur.fetchone()
            if not version or version[0] is None:
                raise RuntimeError("请先完成数据库版本 005 升级。")
            before = counts(cur)
            need = {t: max(0, targets[t] - before[t]) for t in targets}
            cur.execute("SELECT CURRENT_TIMESTAMP")
            now = cur.fetchone()[0]
            cur.execute("SELECT max_books, loan_days FROM borrowing_rules WHERE id=1")
            max_books, days = cur.fetchone()
            cats = select(cur, "SELECT id,name FROM categories ORDER BY id")
            names = {name for _, name in cats}
            extras = [name for name in SUBJECTS if name not in names]
            extra_names = extras[:need["categories"]]
            extra_names += [f"测试分类-{token}-{i}" for i in range(need["categories"] - len(extra_names))]
            batch(cur, "INSERT INTO categories(name) VALUES (%s)", [(n,) for n in extra_names])
            if extra_names:
                audit_insert_rows(cur, "categories", "name IN (" + ", ".join(["%s"] * len(extra_names)) + ")", extra_names)
            cats = select(cur, "SELECT id,name FROM categories ORDER BY id")
            books = []
            for i in range(need["books"]):
                cat_id, subject = rng.choice(cats)
                title = f"{subject}{rng.choice(TOPICS)}（模拟第{i + 1}册）"
                author = rng.choice(SURNAMES) + rng.choice(GIVEN)
                books.append((f"T{token}{i:07d}", title, author, "模拟图书出版社", cat_id))
            batch(cur, "INSERT INTO books(isbn,title,author,publisher,category_id) VALUES (%s,%s,%s,%s,%s)", books)
            book_ids = [r[0] for r in select(cur, "SELECT id FROM books WHERE isbn LIKE %s ORDER BY id", (f"T{token}%",))]
            if books:
                audit_insert_rows(cur, "books", "isbn LIKE %s", (f"T{token}%",))
            if need["book_copies"] and not book_ids:
                raise ValueError("没有本批新书可关联馆藏副本；为保护现有数据已停止。")
            copies = [(book_ids[i % len(book_ids)], f"T{token}-{i:07d}", f"{chr(65+i%8)}-{i%60+1:02d}")
                      for i in range(need["book_copies"])]
            batch(cur, "INSERT INTO book_copies(book_id,barcode,location) VALUES (%s,%s,%s)", copies)
            copy_rows = select(cur, "SELECT id,book_id FROM book_copies WHERE barcode LIKE %s ORDER BY id", (f"T{token}-%",))
            if copies:
                audit_insert_rows(cur, "book_copies", "barcode LIKE %s", (f"T{token}-%",))
            users = [(f"test_{token}_{i:06d}", rng.choice(SURNAMES) + rng.choice(GIVEN), "!", "reader")
                     for i in range(need["users"])]
            # 模拟账户仅供数据测试，使用无法通过密码验证的标记。
            batch(cur, "INSERT INTO users(username,name,password_hash,role) VALUES (%s,%s,%s,%s)", users)
            user_prefix = f"test!_{token}!_%"
            user_ids = [r[0] for r in select(cur, "SELECT id FROM users WHERE username LIKE %s ESCAPE '!' ORDER BY id", (user_prefix,))]
            if users:
                audit_insert_rows(cur, "users", "username LIKE %s ESCAPE '!'", (user_prefix,))
            if (need["loans"] or need["reservations"]) and (not user_ids or not copy_rows):
                raise ValueError("缺少本批新读者或馆藏；不向原有读者或馆藏写入模拟流通记录。")
            rng.shuffle(user_ids)
            copy_rows = list(copy_rows)
            rng.shuffle(copy_rows)
            loans = []
            fulfilled = []
            active = min(need["loans"] // 10, 1000, len(copy_rows), len(user_ids) * max_books)
            historical = need["loans"] - active
            # 同一轮每个副本最多借一次；不同轮次时间不重叠。
            # 每个读者同一轮最多借 max_books 册。
            capacity = min(len(copy_rows), len(user_ids) * max_books)
            rounds = (historical + capacity - 1) // capacity if historical else 0
            for i in range(historical):
                cycle, slot = divmod(i, capacity)
                copy_id, book_id = copy_rows[slot]
                user = user_ids[(slot + cycle) % len(user_ids)]
                borrowed = now - timedelta(days=(rounds-cycle+1)*(days+2), hours=slot%12)
                due = borrowed + timedelta(days=days)
                returned = borrowed + timedelta(days=min(days, 1+slot%5))
                loans.append((user, copy_id, borrowed, due, returned))
                fulfilled.append((user, book_id, borrowed))
            for i in range(active):
                user = user_ids[i % len(user_ids)]
                copy_id, _ = copy_rows[i]
                # 一半正常借出，一半逾期，仍满足一册仅有一条未归还记录。
                borrowed = now - timedelta(days=days+2 if i%2 else min(days-1, 3), hours=1)
                loans.append((user, copy_id, borrowed, borrowed+timedelta(days=days), None))
            batch(cur, "INSERT INTO loans(user_id,copy_id,borrowed_at,due_at,returned_at) VALUES (%s,%s,%s,%s,%s)", loans)
            reservations = []
            waiting_pairs = set()
            rng.shuffle(fulfilled)
            for i in range(need["reservations"]):
                if i%3 == 0 and fulfilled:
                    user, book, borrowed = fulfilled.pop()
                    reservations.append((user,book,borrowed-timedelta(days=1),borrowed,"fulfilled"))
                else:
                    user = user_ids[i % len(user_ids)]
                    book = book_ids[i % len(book_ids)]
                    pair = (user, book)
                    waiting = i%3 == 1 and pair not in waiting_pairs
                    if waiting:
                        waiting_pairs.add(pair)
                    created = now - timedelta(days=1+i%20)
                    reservations.append((user,book,created,None if waiting else created+timedelta(hours=2),
                                         "waiting" if waiting else "cancelled"))
            batch(cur, "INSERT INTO reservations(user_id,book_id,created_at,closed_at,status) VALUES (%s,%s,%s,%s,%s)", reservations)
            # 仅记录本批新读者的真实流通数据；历史审计及其他读者数据不动。
            for table, records in (("loans", loans), ("reservations", reservations)):
                if records:
                    audit_insert_rows(cur, table, "user_id IN (SELECT id FROM users WHERE username LIKE %s ESCAPE '!')", (user_prefix,))
            # 只更新本批新书的出版社补足日志，审计与更新同一事务。
            current = counts(cur)
            gap = max(0, targets["audit_logs"]-current["audit_logs"])
            if gap and book_ids:
                for offset in range(0, gap, len(book_ids)):
                    ids = book_ids[:min(len(book_ids), gap-offset)]
                    for start in range(0, len(ids), 1000):
                        audit_publisher_update(cur, ids[start:start + 1000], f"模拟出版社-{offset//len(book_ids)+1}")
            after = counts(cur)
            for table in targets:
                expected = max(before[table], targets[table])
                if table != "audit_logs" and after[table] != expected:
                    raise RuntimeError(f"{table}: {after[table]} != {expected}")
            # 校验本批未归还记录与活跃读者的借阅上限。
            cur.execute("""SELECT COUNT(*) FROM (
                SELECT l.user_id FROM loans l JOIN users u ON u.id=l.user_id
                WHERE u.username LIKE %s ESCAPE '!' AND l.returned_at IS NULL
                GROUP BY l.user_id HAVING COUNT(*)>%s) AS violations""", (user_prefix,max_books))
            if cur.fetchone()[0]:
                raise RuntimeError("模拟读者超出借阅上限")
        conn.commit()
        for table in targets:
            print(f"{table}: {before[table]:,} -> {after[table]:,}", flush=True)
        print(f"TOTAL: {sum(after.values()):,}", flush=True)
        if after["audit_logs"] != targets["audit_logs"]:
            print("Audit target differs: existing logs preserved; no fake log rows inserted.")
        return after
    except BaseException:
        conn.rollback()
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db-port", type=int, default=os.getenv("LIBRARY_DB_PORT", "3308"))
    args = parser.parse_args()
    with connect(args.db_port, PASSWORD.read_text(encoding="ascii").strip(),
                 database="library", autocommit=False) as conn:
        with conn.cursor() as cur:
            check_instance(cur, DATA)
        seed(conn)


if __name__ == "__main__":
    main()
