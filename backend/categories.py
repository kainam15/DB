# 分类模块：查询、新增、改名和删除图书分类；写操作仅限管理员。
from fastapi import APIRouter, Depends, HTTPException

from backend.auth import admin, current_user
from backend.database import engine, list_rows, write
from backend.services.audit import change
from backend.schemas import DEFAULT_PAGE_SIZE, Category, Id, Page, PageSize


router = APIRouter(prefix="/categories")


@router.get("", name="categories")
def list_categories(page: Page | None = None, size: PageSize = DEFAULT_PAGE_SIZE, user=Depends(current_user)):
    with engine.connect() as conn:
        return list_rows(conn, "id, name", "FROM categories", "id", {}, page, size)


@router.post("", status_code=201, name="add_category")
def create_category(data: Category, user=Depends(admin)):
    def insert(conn):
        result = change(conn, user["id"], "categories", "insert", "INSERT INTO categories (name) VALUES (:name)", data.model_dump())
        return {"id": result.lastrowid}
    return write(insert)


@router.put("/{category_id}")
def update_category(category_id: Id, data: Category, user=Depends(admin)):
    def update(conn):
        result = change(conn, user["id"], "categories", "update", "UPDATE categories SET name = :name WHERE id = :id", data.model_dump() | {"id": category_id}, category_id)
        if not result.rowcount:
            raise HTTPException(404, "分类不存在")
        return {"id": category_id}
    return write(update)


@router.delete("/{category_id}")
def delete_category(category_id: Id, user=Depends(admin)):
    def delete(conn):
        result = change(conn, user["id"], "categories", "delete", "DELETE FROM categories WHERE id = :id", {"id": category_id}, category_id)
        if not result.rowcount:
            raise HTTPException(404, "分类不存在")
        return {"id": category_id}
    return write(delete)
