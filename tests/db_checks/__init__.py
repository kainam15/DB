import pymysql


def expect_mysql(cursor, sql, code, args=None):
    try:
        cursor.execute(sql, args)
    except pymysql.MySQLError as exc:
        assert exc.args[0] == code, (sql, exc.args)
    else:
        raise AssertionError(f"Expected MySQL error {code}: {sql}")
