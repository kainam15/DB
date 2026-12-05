# 请求模型：FastAPI 根据 Pydantic 定义自动校验输入；不合规返回 422。
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints


# 可复用的字段约束：编号、分页范围、搜索词和账号名称等。
Id = Annotated[int, Field(gt=0, le=2147483647)]
DEFAULT_PAGE_SIZE = 20
Page = Annotated[int, Field(ge=1, le=100000)]
PageSize = Annotated[int, Field(ge=1, le=100)]
SearchTerm = Annotated[str, StringConstraints(max_length=200)]
Name = Annotated[str, StringConstraints(min_length=1, max_length=80, pattern=r"\S")]
Username = Annotated[str, StringConstraints(min_length=1, max_length=60, pattern=r"\S")]
PASSWORD_MAX_LENGTH = 128
NewPassword = Annotated[str, StringConstraints(min_length=8, max_length=PASSWORD_MAX_LENGTH)]


class InventoryStatus(StrEnum):
    CIRCULATING = "circulating"
    LOST = "lost"
    RETIRED = "retired"


class Login(BaseModel):
    username: Username
    password: str = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


# 书目表单字段；数据库实际列和约束另见 database/objects/tables/books.sql。
class Book(BaseModel):
    isbn: str = Field(min_length=1, max_length=20, pattern=r"\S")
    title: str = Field(min_length=1, max_length=200, pattern=r"\S")
    author: str = Field(min_length=1, max_length=120, pattern=r"\S")
    publisher: str = Field(default="", max_length=120)
    category_id: Id


class Category(BaseModel):
    name: Name


class ActiveStatus(BaseModel):
    is_active: bool


class CopyDetails(BaseModel):
    barcode: str = Field(min_length=1, max_length=50, pattern=r"\S")
    location: str = Field(min_length=1, max_length=100, pattern=r"\S")


class Copy(CopyDetails):
    book_id: Id


class CopyUpdate(CopyDetails):
    inventory_status: InventoryStatus


class ReaderUpdate(BaseModel):
    username: Username
    name: Name


class ReaderCreate(ReaderUpdate):
    password: NewPassword


class ReaderPassword(BaseModel):
    password: NewPassword


# 借出指定实体单册，预约指定书目，因此两个请求模型不同。
class Borrow(BaseModel):
    user_id: Id
    copy_id: Id


class Reserve(BaseModel):
    book_id: Id


# 借阅规则表单的允许范围，不是数据库中当前生效的规则值。
class Rules(BaseModel):
    max_books: int = Field(ge=1, le=100)
    loan_days: int = Field(ge=1, le=365)
    max_renewals: int | None = Field(default=None, ge=0, le=10)
