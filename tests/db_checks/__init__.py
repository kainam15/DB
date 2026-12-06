import pymysql


def expect_mysql(cursor, sql, code, args=None):
    try:
        cursor.execute(sql, args)
    except pymysql.MySQLError as exc:
        assert exc.args[0] == code, (sql, exc.args)
    else:
        raise AssertionError(f"Expected MySQL error {code}: {sql}")

from contextlib import contextmanager
from unittest.mock import patch


@contextmanager
def application_services(instance):
    """仅将业务服务的 engine 指向临时测试库，绝不连接日常开发库。"""
    from sqlalchemy import URL, create_engine
    from backend import database
    from backend.services import circulation
    engine = create_engine(URL.create("mysql+pymysql", username="library_app",
                                      password=instance.app_password, host="127.0.0.1",
                                      port=instance.port, database="library", query={"charset": "utf8mb4"}))
    try:
        with patch.object(database, "engine", engine):
            yield circulation
    finally:
        engine.dispose()
