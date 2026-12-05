"""Run against a disposable demo database; creates a uniquely named book and copies."""
import json
import os
import uuid
from concurrent.futures import ThreadPoolExecutor
from urllib.request import Request, urlopen
from urllib.error import HTTPError

BASE = os.getenv("LIBRARY_TEST_BASE", "http://127.0.0.1:8000/api")
def call(path, method="GET", data=None, token=None, expected=200):
    headers={"Content-Type":"application/json"}
    if token:
        headers["Authorization"]="Bearer "+token
    req=Request(BASE+path, data=json.dumps(data).encode() if data is not None else None, headers=headers, method=method)
    try:
        with urlopen(req,timeout=15) as res:
            status, body=res.status,json.load(res)
    except HTTPError as exc:
        status,body=exc.code,json.load(exc)
    assert status==expected,(path,status,expected,body)
    return body

def main():
    call("/health")
    call("/books",expected=401)
    password = os.getenv("DEMO_PASSWORD", "demo1234")
    a=call("/login","POST",{"username":"admin","password":password})["token"]
    s=call("/login","POST",{"username":"student","password":password})
    s2=call("/login","POST",{"username":"student2","password":password})
    call("/readers",token=s["token"],expected=403)
    call("/login","POST",{"username":"admin","password":"wrong"},expected=401)
    suffix=uuid.uuid4().hex[:10]
    book=call("/books","POST",{"isbn":"TEST"+suffix,"title":"验收测试"+suffix,"author":"测试","category_id":1},a,201)["id"]
    copy=call("/copies","POST",{"book_id":book,"barcode":"T"+suffix,"location":"TEST"},a,201)["id"]
    assert call("/books?q="+suffix,token=a)[0]["available"]==1
    def attempt(reader):
        try:
            result=call("/loans","POST",{"user_id":reader,"copy_id":copy},a,201)
            return (201,result["id"],reader)
        except AssertionError as exc:
            path,status,expected,body=exc.args[0]
            assert status==409,(path,status,body)
            return (409,None,reader)
    with ThreadPoolExecutor(max_workers=2) as pool:
        result=list(pool.map(attempt,[s["user"]["id"],s2["user"]["id"]]))
    assert sorted(r[0] for r in result)==[201,409],result
    _,loan,reader=next(r for r in result if r[0]==201)
    assert call("/books?q="+suffix,token=a)[0]["available"]==0
    for person in (s,s2):
        visible=any(row["id"]==loan for row in call("/loans",token=person["token"]))
        assert visible==(person["user"]["id"]==reader)
    call(f"/loans/{loan}/return","POST",token=a)
    call(f"/loans/{loan}/return","POST",token=a,expected=409)
    assert call("/books?q="+suffix,token=a)[0]["available"]==1
    assert any(row["id"]==loan and row["status"]=="returned" for row in call("/loans",token=a))
    print("PASS: health, login, permissions, book/copy creation, search, concurrent borrowing, reader isolation, return, duplicate return, availability")

if __name__=="__main__":
    main()
