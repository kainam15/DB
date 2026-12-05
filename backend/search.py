def literal_pattern(value, *, prefix=False):
    escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"{escaped}%" if prefix else f"%{escaped}%"


def candidate_books(q, match):
    if match == "isbn":
        return "SELECT id FROM books WHERE isbn=:q", {"q": q}
    if match == "prefix":
        sql = " UNION DISTINCT ".join(f"SELECT id FROM books WHERE {field} LIKE :q ESCAPE '!'"
                                      for field in ("title", "author", "isbn"))
        return sql, {"q": literal_pattern(q, prefix=True)}
    if match == "fulltext":
        return "SELECT id FROM books WHERE MATCH(title,author) AGAINST(:q IN NATURAL LANGUAGE MODE)", {"q": q}
    return """SELECT id FROM books WHERE title LIKE :q ESCAPE '!' OR author LIKE :q ESCAPE '!'
        OR isbn LIKE :q ESCAPE '!'""", {"q": literal_pattern(q)}
