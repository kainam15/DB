# 借阅规则：读取和修改 borrowing_rules 表中的唯一规则记录（id=1）。
from fastapi import APIRouter, Depends

from backend.auth import admin, current_user
from backend.database import engine, one, write
from backend.services.audit import change
from backend.schemas import Rules


router = APIRouter(prefix="/rules")
SELECT_RULES = """
    SELECT max_books, loan_days, max_renewals
    FROM borrowing_rules
    WHERE id = 1
"""


@router.get("", name="rules")
def get_borrowing_rules(user=Depends(current_user)):
    with engine.connect() as conn:
        return one(conn, SELECT_RULES)


# 仅管理员可修改；COALESCE 在未传续借次数时保留原值。
@router.put("", name="update_rules")
def update_borrowing_rules(data: Rules, user=Depends(admin)):
    def update(conn):
        change(conn, user["id"], "borrowing_rules", "update", """
            UPDATE borrowing_rules
            SET max_books = :max_books, loan_days = :loan_days,
                max_renewals = COALESCE(:max_renewals, max_renewals)
            WHERE id = 1
        """, data.model_dump(), 1)
        return one(conn, SELECT_RULES)
    return write(update)
