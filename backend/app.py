from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from backend import auth, catalog, circulation, readers, reports
from backend.database import RETRYABLE, engine


app = FastAPI(title="校园图书借阅管理系统")


@app.get("/api/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


@app.exception_handler(RequestValidationError)
def validation_error(request, exc):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()
    ]})


@app.exception_handler(DBAPIError)
def database_error(request, exc):
    code = exc.orig.args[0]
    if code in RETRYABLE:
        return JSONResponse(status_code=503, content={"detail": "数据库暂时繁忙，请稍后重试"}, headers={"Retry-After": "1"})
    conflicts = {
        1062: "唯一编号或名称已存在",
        1451: "记录已有馆藏、书目或历史引用，无法删除",
        1452: "关联记录不存在",
    }
    if code in conflicts:
        return JSONResponse(status_code=409, content={"detail": conflicts[code]})
    if code in (1265, 1406, 3819):
        return JSONResponse(status_code=422, content={"detail": "输入不符合数据库约束"})
    raise exc


for router in (auth.router, catalog.router, circulation.router, readers.router, reports.router):
    app.include_router(router, prefix="/api")
