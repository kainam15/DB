# 错误映射层：将输入错误、数据库约束错误及业务错误转换为前端提示。
from fastapi.responses import JSONResponse


RETRYABLE = {1205, 1213}
INTEGRITY_ERRORS = {
    1062: "唯一编号或名称已存在",
    1451: "记录已有馆藏、书目或历史引用，无法删除",
    1452: "关联记录不存在",
}
# 键对应存储过程的 SIGNAL MESSAGE_TEXT，值为 HTTP 状态码及中文提示。
BUSINESS_ERRORS = {
    "reader_unavailable": (404, "读者不存在或已停用"),
    "copy_missing": (404, "馆藏不存在"),
    "copy_unavailable": (409, "该馆藏已停用、遗失或报废"),
    "copy_already_borrowed": (409, "该馆藏已经借出"),
    "borrow_limit": (409, "已达到借阅上限"),
    "reserved_for_other": (409, "其他读者在预约队列中优先"),
    "loan_missing": (404, "借阅记录不存在"),
    "already_returned": (409, "该图书已经归还"),
    "renew_unavailable": (409, "该借阅已归还、逾期或暂停流通"),
    "renew_limit": (409, "已达到续借上限"),
    "reservation_unavailable": (409, "该图书暂不可预约"),
    "reservation_exists": (409, "已有该图书的待处理预约"),
    "reservation_missing": (404, "预约不存在"),
    "reservation_closed": (409, "预约已处理"),
}


def validation_error(request, exc):
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": error["loc"], "msg": error["msg"], "type": error["type"]} for error in exc.errors()
    ]})


def database_error(request, exc):
    code = exc.orig.args[0]
    if code in RETRYABLE:
        return JSONResponse(status_code=503, content={"detail": "数据库暂时繁忙，请稍后重试"}, headers={"Retry-After": "1"})
    if code in INTEGRITY_ERRORS:
        return JSONResponse(status_code=409, content={"detail": INTEGRITY_ERRORS[code]})
    if code in (1265, 1406, 3819):
        return JSONResponse(status_code=422, content={"detail": "输入不符合数据库约束"})
    raise exc
