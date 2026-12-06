# 读者管理：管理员创建、编辑、启停读者以及重置密码。
from fastapi import APIRouter, Depends, HTTPException

from backend.auth import admin
from backend.database import engine, list_rows, one, write
from backend.passwords import password_hash
from backend.services.audit import change
from backend.schemas import DEFAULT_PAGE_SIZE, ActiveStatus, Id, Page, PageSize, ReaderCreate, ReaderPassword, ReaderUpdate, SearchTerm
from backend.search import escape_like_pattern


router = APIRouter(prefix="/readers")


@router.get("", name="readers")
def list_readers(q: SearchTerm = "", is_active: bool | None = None, id: Id | None = None,
                 page: Page | None = None, size: PageSize = DEFAULT_PAGE_SIZE,
                 include_total: bool = True, user=Depends(admin)):
    conditions = ["role = 'reader'"]
    params = {}
    if id is not None:
        conditions.append("id = :id")
        params["id"] = id
    if is_active is not None:
        conditions.append("is_active = :is_active")
        params["is_active"] = is_active
    if keyword := q.strip():
        conditions.append("(username LIKE :q ESCAPE '!' OR name LIKE :q ESCAPE '!')")
        params["q"] = escape_like_pattern(keyword)
    source = "FROM users\nWHERE " + " AND ".join(conditions)
    with engine.connect() as conn:
        return list_rows(conn, "id, username, name, is_active", source, "id", params, page, size,
                         include_total=include_total)


@router.post("", status_code=201, name="add_reader")
def create_reader(data: ReaderCreate, user=Depends(admin)):
    # 明文密码不直接入库，先生成哈希，再组成 INSERT 参数。
    params = data.model_dump(exclude={"password"}) | {"hash": password_hash(data.password)}

    def insert(conn):
        result = change(conn, user["id"], "users", "insert", """
            INSERT INTO users (username, name, password_hash)
            VALUES (:username, :name, :hash)
        """, params)
        return {"id": result.lastrowid}
    return write(insert)


# 复用读者更新 SQL；字段表达式由内部调用方固定提供，用户数据走参数绑定。
def update_reader_fields(conn, actor_id, assignments, reader_id, params):
    result = change(conn, actor_id, "users", "update", f"UPDATE users\nSET {assignments}\nWHERE id = :id AND role = 'reader'", params | {"id": reader_id}, reader_id)
    if not result.rowcount:
        raise HTTPException(404, "读者不存在")
    return {"id": reader_id}


@router.put("/{reader_id}")
def update_reader(reader_id: Id, data: ReaderUpdate, user=Depends(admin)):
    return write(lambda conn: update_reader_fields(conn, user["id"], "username = :username, name = :name",
                                                               reader_id, data.model_dump()))


@router.patch("/{reader_id}/status")
def set_reader_status(reader_id: Id, data: ActiveStatus, user=Depends(admin)):
    def update(conn):
        reader = one(conn, """
            SELECT is_active
            FROM users
            WHERE id = :id AND role = 'reader'
            FOR UPDATE
        """, {"id": reader_id})
        if reader is None:
            raise HTTPException(404, "读者不存在")
        if reader["is_active"] == data.is_active:
            return {"id": reader_id}
        if not data.is_active and one(conn, """
            SELECT id
            FROM reservations
            WHERE user_id = :id AND status = 'waiting'
            LIMIT 1 FOR UPDATE
        """, {"id": reader_id}):
            raise HTTPException(409, "请先处理该读者的待处理预约")
        # 版本递增会立即让该读者已签发的登录令牌失效。
        return update_reader_fields(conn, user["id"], "is_active = :active, auth_version = auth_version + 1",
                                    reader_id, {"active": data.is_active})
    return write(update)


# 重置密码并递增认证版本，使旧登录令牌立即失效。
@router.put("/{reader_id}/password")
def reset_reader_password(reader_id: Id, data: ReaderPassword, user=Depends(admin)):
    value = password_hash(data.password)
    return write(lambda conn: update_reader_fields(conn, user["id"], "password_hash = :hash, auth_version = auth_version + 1",
                                                               reader_id, {"hash": value}))
