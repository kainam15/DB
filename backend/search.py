def escape_like_pattern(value, *, prefix=False):
    escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"{escaped}%" if prefix else f"%{escaped}%"


def build_book_search_query(q, match):
    if match == "isbn":
        return "SELECT id\nFROM books\nWHERE isbn = :q", {"q": q}
    if match == "prefix":
        # 拆成三个可走索引的前缀查询，同一本书可能命中多列，只保留一个 id。
        sql = "\nUNION DISTINCT\n".join(
            f"SELECT id\nFROM books\nWHERE {field} LIKE :q ESCAPE '!'" for field in ("title", "author", "isbn")
        )
        return sql, {"q": escape_like_pattern(q, prefix=True)}
    if match == "fulltext":
        return "SELECT id\nFROM books\nWHERE MATCH(title, author) AGAINST(:q IN NATURAL LANGUAGE MODE)", {"q": q}
    return """
        SELECT id
        FROM books
        WHERE title LIKE :q ESCAPE '!' OR author LIKE :q ESCAPE '!' OR isbn LIKE :q ESCAPE '!'
    """, {"q": escape_like_pattern(q)}
