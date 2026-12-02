import os
import hashlib
import hmac
import secrets
import time
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Annotated

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

engine = create_engine(os.getenv("DATABASE_URL", "mysql+pymysql://library:library_demo@127.0.0.1:3308/library?charset=utf8mb4"), pool_pre_ping=True)
SECRET = os.getenv("SESSION_SECRET") or secrets.token_hex(32)

def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    return salt + ":" + hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000).hex()

def check_password(password, stored):
    return hmac.compare_digest(hash_password(password, stored.split(":")[0]), stored)

def token(uid):
    value = f"{uid}.{int(time.time()) + 8*3600}"
    return value + "." + hmac.new(SECRET.encode(), value.encode(), "sha256").hexdigest()

def rows(conn, sql, params=None):
    return [dict(r) for r in conn.execute(text(sql), params or {}).mappings()]

def one(conn, sql, params=None):
    return conn.execute(text(sql), params or {}).mappings().first()

@asynccontextmanager
async def lifespan(app):
    if os.getenv("DEMO_SEED", "1") == "1":
        with engine.begin() as conn:
            for username, name, role in [("admin","图书管理员","admin"),("student","演示读者","reader"),("student2","第二位读者","reader")]:
                if not one(conn,"SELECT id FROM users WHERE username=:u",{"u":username}):
                    conn.execute(text("INSERT INTO users(username,name,password_hash,role) VALUES(:u,:n,:p,:r)"),{"u":username,"n":name,"p":hash_password("demo1234"),"r":role})
    yield

app = FastAPI(title="校园图书借阅管理系统", lifespan=lifespan)

def current_user(authorization: Annotated[str | None, Header()] = None):
    try:
        raw = authorization.removeprefix("Bearer ")
        uid, expiry, sig = raw.split(".")
        expected = hmac.new(SECRET.encode(), f"{uid}.{expiry}".encode(), "sha256").hexdigest()
        if not hmac.compare_digest(sig,expected) or int(expiry) <= time.time():
            raise ValueError()
        with engine.connect() as conn:
            user = one(conn,"SELECT id,username,name,role FROM users WHERE id=:id",{"id":int(uid)})
        if user:
            return dict(user)
    except (AttributeError, ValueError):
        pass
    raise HTTPException(401,"请先登录")

def admin(user=Depends(current_user)):
    if user["role"] != "admin":
        raise HTTPException(403,"仅管理员可执行此操作")
    return user

class Login(BaseModel):
    username: str = Field(min_length=1,max_length=60)
    password: str = Field(min_length=1,max_length=128)

class Book(BaseModel):
    isbn: str = Field(min_length=1,max_length=20)
    title: str = Field(min_length=1,max_length=200)
    author: str = Field(min_length=1,max_length=120)
    publisher: str = Field(default="",max_length=120)
    category_id: int = Field(gt=0)

class Copy(BaseModel):
    book_id: int = Field(gt=0)
    barcode: str = Field(min_length=1,max_length=50)
    location: str = Field(min_length=1,max_length=100)

class Borrow(BaseModel):
    user_id: int = Field(gt=0)
    copy_id: int = Field(gt=0)

class Rules(BaseModel):
    max_books: int = Field(ge=1,le=100)
    loan_days: int = Field(ge=1,le=365)

@app.get("/api/health")
def health():
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status":"ok"}

@app.post("/api/login")
def login(data: Login):
    with engine.connect() as conn:
        u = one(conn,"SELECT * FROM users WHERE username=:u",{"u":data.username})
    if not u or not check_password(data.password,u["password_hash"]):
        raise HTTPException(401,"用户名或密码错误")
    return {"token":token(u["id"]),"user":{k:u[k] for k in ("id","username","name","role")}}

@app.get("/api/categories")
def categories(user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn,"SELECT * FROM categories ORDER BY id")

@app.get("/api/books")
def books(q: str = Query("",max_length=200), user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn, """SELECT b.*,g.name AS category,COUNT(c.id) AS total,
        COUNT(c.id)-COUNT(l.id) AS available FROM books b JOIN categories g ON b.category_id=g.id
        LEFT JOIN book_copies c ON c.book_id=b.id LEFT JOIN loans l ON l.active_copy_id=c.id
        WHERE b.title LIKE :q OR b.author LIKE :q OR b.isbn LIKE :q
        GROUP BY b.id,g.name ORDER BY b.id""",{"q":f"%{q}%"})

@app.post("/api/books",status_code=201)
def add_book(data: Book, user=Depends(admin)):
    try:
        with engine.begin() as conn:
            result=conn.execute(text("INSERT INTO books(isbn,title,author,publisher,category_id) VALUES(:isbn,:title,:author,:publisher,:category_id)"),data.model_dump())
            return {"id":result.lastrowid}
    except IntegrityError:
        raise HTTPException(409,"ISBN 重复或分类不存在")

@app.get("/api/copies")
def copies(book_id: int | None = None,user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn,"""SELECT c.*,b.title,CASE WHEN l.id IS NULL THEN 'available' ELSE 'borrowed' END AS status
        FROM book_copies c JOIN books b ON c.book_id=b.id LEFT JOIN loans l ON l.active_copy_id=c.id
        WHERE (:book IS NULL OR c.book_id=:book) ORDER BY c.id""",{"book":book_id})

@app.post("/api/copies",status_code=201)
def add_copy(data: Copy,user=Depends(admin)):
    try:
        with engine.begin() as conn:
            result=conn.execute(text("INSERT INTO book_copies(book_id,barcode,location) VALUES(:book_id,:barcode,:location)"),data.model_dump())
            return {"id":result.lastrowid}
    except IntegrityError:
        raise HTTPException(409,"馆藏编号重复或图书不存在")

@app.get("/api/readers")
def readers(user=Depends(admin)):
    with engine.connect() as conn:
        return rows(conn,"SELECT id,username,name FROM users WHERE role='reader' ORDER BY id")

@app.get("/api/rules")
def rules(user=Depends(current_user)):
    with engine.connect() as conn:
        return dict(one(conn,"SELECT max_books,loan_days FROM borrowing_rules WHERE id=1"))

@app.put("/api/rules")
def update_rules(data: Rules,user=Depends(admin)):
    with engine.begin() as conn:
        conn.execute(text("UPDATE borrowing_rules SET max_books=:max_books,loan_days=:loan_days WHERE id=1"),data.model_dump())
    return data

@app.get("/api/loans")
def loans(user=Depends(current_user)):
    with engine.connect() as conn:
        return rows(conn,"""SELECT l.id,l.user_id,u.name AS reader,c.barcode,b.title,l.borrowed_at,l.due_at,l.returned_at,
        CASE WHEN l.returned_at IS NOT NULL THEN 'returned' WHEN l.due_at<CURRENT_TIMESTAMP THEN 'overdue' ELSE 'borrowed' END AS status
        FROM loans l JOIN users u ON u.id=l.user_id JOIN book_copies c ON c.id=l.copy_id JOIN books b ON b.id=c.book_id
        WHERE (:is_admin=1 OR l.user_id=:uid) ORDER BY l.id DESC""",{"is_admin":int(user["role"]=="admin"),"uid":user["id"]})

@app.post("/api/loans",status_code=201)
def borrow(data: Borrow,user=Depends(admin)):
    try:
        with engine.begin() as conn:
            reader=one(conn,"SELECT id FROM users WHERE id=:id AND role='reader' FOR UPDATE",{"id":data.user_id})
            if not reader:
                raise HTTPException(404,"读者不存在")
            copy=one(conn,"SELECT id FROM book_copies WHERE id=:id FOR UPDATE",{"id":data.copy_id})
            if not copy:
                raise HTTPException(404,"馆藏不存在")
            if one(conn,"SELECT id FROM loans WHERE active_copy_id=:id FOR UPDATE",{"id":data.copy_id}):
                raise HTTPException(409,"该馆藏已经借出")
            rule=one(conn,"SELECT max_books,loan_days FROM borrowing_rules WHERE id=1")
            active=rows(conn,"SELECT id FROM loans WHERE user_id=:uid AND returned_at IS NULL FOR UPDATE",{"uid":data.user_id})
            if len(active)>=rule["max_books"]:
                raise HTTPException(409,"已达到借阅上限")
            result=conn.execute(text("INSERT INTO loans(user_id,copy_id,borrowed_at,due_at) VALUES(:u,:c,CURRENT_TIMESTAMP,TIMESTAMPADD(DAY,:days,CURRENT_TIMESTAMP))"),{"u":data.user_id,"c":data.copy_id,"days":rule["loan_days"]})
            return {"id":result.lastrowid}
    except IntegrityError:
        raise HTTPException(409,"馆藏已被借出或数据冲突，请刷新")

@app.post("/api/loans/{loan_id}/return")
def return_book(loan_id: int,user=Depends(admin)):
    with engine.begin() as conn:
        loan=one(conn,"SELECT user_id,copy_id FROM loans WHERE id=:id",{"id":loan_id})
        if not loan:
            raise HTTPException(404,"借阅记录不存在")
        one(conn,"SELECT id FROM users WHERE id=:id FOR UPDATE",{"id":loan["user_id"]})
        one(conn,"SELECT id FROM book_copies WHERE id=:id FOR UPDATE",{"id":loan["copy_id"]})
        result=conn.execute(text("UPDATE loans SET returned_at=CURRENT_TIMESTAMP WHERE id=:id AND returned_at IS NULL"),{"id":loan_id})
        if result.rowcount!=1:
            raise HTTPException(409,"该图书已经归还")
    return {"status":"returned"}
