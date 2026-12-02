# 开发与运行指南

## Windows 本地运行

前置条件：Python 3.11、Node.js、MySQL 8.0（使用已安装的 `mysqld.exe`，不要求系统 MySQL 服务停止）。首次执行 `setup.cmd` 安装 Python 和 Node 依赖；日常在根目录执行 `start.cmd` 即可。若 MySQL 安装位置非默认路径，设置 `MYSQL_BIN` 为其 `bin` 目录。

- 网页：http://localhost:3000
- API 文档：http://localhost:8000/docs
- MySQL：127.0.0.1:3308，数据库 `library`，账号 `library`，密码 `library_demo`（仅演示）。使用独立 `.local/mysql/` 数据目录，不占用系统 MySQL 的 3306 端口。
- 管理员 `admin`、读者 `student` / `student2` 的演示密码均为 `demo1234`。

首次启动自动创建独立数据库并执行 `database/` 下的 SQL，之后保留所有数据。已有数据库不会被覆盖。若需在全新项目中恢复 SQL 备份，可运行 `start.cmd --init-only --import-sql 路径`，随后正常启动。初始化失败时不要直接删除数据，先查看日志。

## 现场修改

`start.cmd` 启动 Vite（前端热更新）和 Uvicorn（后端自动重载）。修改 `frontend/src/` 或 `backend/` 后保存即可。前后端及数据库均监听本机回环地址。按 Ctrl+C 退出启动窗口，停止本项目进程，数据库正常关闭。

如需分开调试，在数据库运行时，另开终端执行 `.venv\Scripts\python.exe -m uvicorn app:app --app-dir backend --host 127.0.0.1 --port 8000 --reload`，以及 `cd frontend` 后 `npm run dev`（先确保相应端口空闲）。可以通过 `DATABASE_URL` 指定自有 MySQL 连接地址，勿提交真实密码。

## 日志与数据

日志统一追加到 `logs/mysql.log`、`logs/backend.log`、`logs/frontend.log`。数据库文件、随机生成的本地 root 密码及初始化标记保存在 `.local/`，不提交 Git。不要删除该目录，否则会丢失本地数据。演示账号不适用于公开部署。
