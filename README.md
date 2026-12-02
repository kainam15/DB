# 校园图书借阅管理系统 MVP

数据库课程大作业，Vue 3 + FastAPI + MySQL 8.0。独立 Git 项目。

## 启动
启动 Docker Desktop，在项目根目录执行 `docker compose up -d --build`。
网页 http://localhost:3000，接口文档 http://localhost:8000/docs。
MySQL：127.0.0.1:3307，数据库 library，用户 library，密码 library_demo（仅本地演示）。
管理员 admin、读者 student / student2 的演示密码均为 demo1234。
所有端口只绑定本机。演示账户与密码不适用于公开部署。
关闭服务：`docker compose down`（保留数据）。初始化 SQL 仅在空数据卷首次启动时执行。

## 本地开发
可单独运行数据库：`docker compose up -d db`。
Python 3.11：在根目录运行 `py -3.11 -m venv .venv`，
然后 `.venv\Scripts\python -m pip install -r backend/requirements.txt`，
`.venv\Scripts\python -m uvicorn app:app --app-dir backend --port 8000`。
另开终端：`cd frontend`、`npm install`、`npm run dev`。
如使用自有 MySQL，先执行 database 下两个 SQL 文件，并将 DATABASE_URL 环境变量设置为实际数据库连接字符串（不得提交真实密码）。

### 本地运行日志（Windows）
前后端在终端直接运行时会输出日志。若需后台运行并保存日志，在项目根目录执行以下 PowerShell 命令（先停止已运行的本地前后端，确保端口空闲；数据库保持运行）：

```powershell
New-Item -ItemType Directory -Force logs | Out-Null
$root = (Get-Location).Path
$stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
Start-Process -FilePath "$root\.venv\Scripts\python.exe" -ArgumentList '-m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000' -WorkingDirectory $root -RedirectStandardOutput "$root\logs\backend.$stamp.stdout.log" -RedirectStandardError "$root\logs\backend.$stamp.stderr.log"
Start-Process -FilePath 'node.exe' -ArgumentList 'node_modules/vite/bin/vite.js --host 127.0.0.1 --port 3000 --strictPort' -WorkingDirectory "$root\frontend" -RedirectStandardOutput "$root\logs\frontend.$stamp.stdout.log" -RedirectStandardError "$root\logs\frontend.$stamp.stderr.log"
```

日志统一保存在 `logs/`，文件名含启动时间，避免覆盖历史日志。旧的根目录日志需在对应进程停止后移入该目录。日志不会提交到 Git。Docker Compose 模式使用 `docker compose logs -f` 查看容器日志。

## 数据库设计
- categories 1:N books 1:N book_copies；users 1:N loans N:1 book_copies。
- ISBN 标识书目，barcode 标识实体馆藏；借阅状态由未归还记录推导，避免双写不一致。
- loans.active_copy_id 生成列的唯一索引从数据库层阻止重复借出；归还后为 NULL。
- 借阅/归还事务先锁读者再锁馆藏，检查上限、可用性后写入记录。
- 借阅期限、最大借书量通过 borrowing_rules 配置；应还日期在借阅时确定。
- v_current_loans 视图展示当前借阅、读者、馆藏与逾期状态。

## MVP范围
管理员登录、读者登录、书目与馆藏入库、搜索、借还书、借阅历史、逾期、借阅规则。
预约、续借、注册、用户管理、图书编辑删除、统计报表留待下一阶段。
参考 Koha 和 Evergreen 的书目/单册/流通记录区分思想，未复制源码。

## 验收
启动后运行 `py -3.11 tests/smoke.py`。测试会创建独有测试书目、借阅并归还，保留测试历史，建议仅在演示库执行。
