import os
import pyodbc

def main():
    driver = os.getenv("MYSQL_ODBC_DRIVER") or next(
        (d for d in pyodbc.drivers()
         if "mysql" in d.lower() and "unicode" in d.lower()), None)
    if not driver:
        raise RuntimeError("MySQL Unicode ODBC driver not installed")
    def quote(s):
        return "{" + s.replace("}", "}}") + "}"
    cs = (f"DRIVER={quote(driver)};SERVER={quote(os.getenv('DB_HOST', '127.0.0.1'))};"
          f"PORT={int(os.getenv('DB_PORT', '3308'))};"
          f"DATABASE={quote(os.getenv('DB_NAME', 'library'))};UID={quote(os.getenv('DB_USER', 'library'))};"
          f"PWD={quote(os.environ['DB_PASSWORD'])};")
    c = pyodbc.connect(cs, autocommit=False, timeout=5)
    try:
        cur = c.cursor()
        try:
            cur.execute("SELECT id,title,author FROM books WHERE id>=? ORDER BY id", 1)
            for row in cur.fetchall():
                print(*row, sep=" | ")
            cur.execute("CREATE TEMPORARY TABLE exp71_demo "
                        "(id INT PRIMARY KEY,title VARCHAR(200)) ENGINE=InnoDB")
            c.commit()
            cur.execute("INSERT INTO exp71_demo VALUES (?,?)", 1, "测试图书")
            c.commit()
            cur.execute("UPDATE exp71_demo SET title=? WHERE id=?", "修改图书", 1)
            c.commit()
            cur.execute("SELECT title FROM exp71_demo WHERE id=?", 1)
            assert cur.fetchone()[0] == "修改图书"
            cur.execute("DELETE FROM exp71_demo WHERE id=?", 1)
            c.rollback()
            cur.execute("SELECT COUNT(*) FROM exp71_demo WHERE id=?", 1)
            assert cur.fetchone()[0] == 1
            cur.execute("DELETE FROM exp71_demo WHERE id=?", 1)
            c.commit()
            cur.execute("SELECT COUNT(*) FROM exp71_demo")
            assert cur.fetchone()[0] == 0
            print("CRUD and rollback PASS")
        finally:
            cur.close()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()

if __name__ == "__main__":
    main()
