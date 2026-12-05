# 后端入口：创建 FastAPI 应用、注册错误处理器，并统一挂载各业务模块。
from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend import auth, books, categories, copies, loans, readers, reports, reservations, rules
from backend.database import engine
from backend.errors import database_error, validation_error


app = FastAPI(title="校园图书借阅管理系统")
app.add_exception_handler(RequestValidationError, validation_error)
app.add_exception_handler(DBAPIError, database_error)


# 健康检查：实际执行一次 SQL，确认 API 与 MySQL 都可用。
@app.get("/api/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


# 路由名称沿用旧值，以保留已有 OpenAPI operationId。
for module in (auth, books, categories, copies, loans, reservations, rules, readers, reports):
    app.include_router(module.router, prefix="/api")
