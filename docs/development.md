# 开发与运行指南

## Windows 本地运行

使用 Python 3.11、Node.js 和 MySQL Server 8.0.26 或更高的 8.0 版本。项目以 MySQL 8.0.46 验证。若 MySQL 的 `bin` 不在 `PATH` 中且采用自定义安装位置，设置 `MYSQL_BIN`。首次运行 `setup.cmd` 安装依赖，日常运行 `start.cmd`。

| 入口           | 默认地址或使用方式                                                |
|----------------|-------------------------------------------------------------------|
| 网页           | [http://localhost:3000](http://localhost:3000)                    |
| OpenAPI        | [http://localhost:8000/docs](http://localhost:8000/docs)          |
| MySQL          | `127.0.0.1:3308/library`，项目数据目录 `.local/mysql`             |
| 网页演示账号   | 管理员 `admin`，读者 `student` 和 `student2`，初始密码 `demo1234` |
| 数据库实验账号 | `library`，本地默认密码 `library_demo`                            |

`start.cmd --db-port 3318 --backend-port 8010 --frontend-port 3010` 可指定端口。应用进程只监听回环地址。按 Ctrl+C 停止启动脚本管理的 Vite、Uvicorn 和独立 MySQL。

在独立终端运行后端时，从项目根目录使用 `.venv\Scripts\python.exe -m uvicorn backend.app:app --host 127.0.0.1 --port 8000`。后端从 `DATABASE_URL` 读取连接配置，或从 `.local/mysql-app-password` 读取启动器生成的服务账号密码。前端在 `frontend/` 使用 `npm run dev`，`API_TARGET` 决定 Vite 代理地址。

### 热重载与会话

`start.cmd` 的启动器监视 `backend/` 下的 Python 文件。保存后通过子进程管道通知 Uvicorn 工作进程退出，再用相同端口和 `SESSION_SECRET` 启动新进程。MySQL 和 Vite 继续运行。若源码保存后存在语法错误，修正并再次保存即可重新启动 API，可在 `logs/backend.log` 查看报错。

Vite 更新页面，或同一个标签页整页刷新时，前端从 `sessionStorage` 恢复令牌。热重载期间请求遇到短暂连接错误时可重试。

令牌有效期为 8 小时。改密、账号启停或令牌失效后需要重新登录。退出会清除当前标签页的会话。完整停止并再次运行 `start.cmd` 会生成新密钥，除非启动时传入相同的 `SESSION_SECRET`。手动运行 Uvicorn 时，可在启动前为当前 PowerShell 会话设置一次密钥。

```powershell
$env:SESSION_SECRET = .venv\Scripts\python.exe -c "import secrets; print(secrets.token_hex(32))"
```

### 配置

按 [.env.example](../.env.example) 的示例在当前 PowerShell 或 cmd 会话设置环境变量。启动脚本读取进程环境。

| 环境变量                                                                 | 用途                                                                            |
|--------------------------------------------------------------------------|---------------------------------------------------------------------------------|
| `MYSQL_BIN`、`LIBRARY_DB_PORT`                                           | MySQL 工具目录和默认端口                                                        |
| `DEMO_SEED`                                                              | `1` 初始化演示书目并补齐缺失的演示账号。设 `0` 可用空书目启动并保留已导入的账户 |
| `DEMO_PASSWORD`                                                          | 首次创建缺失演示账号时使用，默认 `demo1234`                                     |
| `LIBRARY_ADMIN_USERNAME`、`LIBRARY_ADMIN_PASSWORD`、`LIBRARY_ADMIN_NAME` | 指定首次创建的管理员，密码 8–128 字符，姓名可选。已有管理员保留原密码           |
| `LIBRARY_LAB_PASSWORD`                                                   | 首次创建实验账号时使用，旧实验账号密码沿用                                      |
| `DATABASE_URL`、`SESSION_SECRET`                                         | 单独运行后端时可指定连接。设置固定会话密钥可跨后端进程重启保留登录会话          |
| `API_TARGET`、`VITE_SHOW_DEMO`                                           | 手动运行前端时的代理目标，以及是否显示默认演示账号提示                          |

建立无演示账号的新库时，可以在首启前设置以下变量，并为 `LIBRARY_ADMIN_PASSWORD` 提供自己的密码。真实密码和会话密钥应保存在本地安全位置。

```powershell
$env:DEMO_SEED = '0'
$env:LIBRARY_ADMIN_USERNAME = 'librarian'
```

### 数据库账户

`root@localhost` 负责本地初始化、迁移、备份和角色管理，随机密码保存在 `.local/mysql-root-password`。`library_app@localhost` 使用 `library_runtime`，只读视图和审计表，并按表和列权限维护业务资料。借阅、归还、续借和预约写入仅授予指定过程的 `EXECUTE`。`library@localhost` 使用 `library_lab`，能读 `books` 并创建连接级临时表。迁移启动时撤销旧实验账号在 `library.*` 上的直接广泛授权。

## 版本迁移

`database/01-schema.sql` 是固定基线 `000`。启动时使用 `information_schema` 核对旧库主键、外键、唯一键、生成列和必填字段，并检查规则范围。对已有实例，待执行迁移前会写入 `.local/backups/pre-migration-*`。`schema_migrations` 记录按序应用的版本、SHA-256 和完成时间。首次启动执行 `001` 到 `004`，重复启动只应用新增版本。

新建库在基线后运行 `database/default-rules.sql`。开启演示数据时再导入 `database/02-seed.sql`。导入旧库时沿用备份中的借阅规则。

仅迁移或首次导入可以使用以下命令。`--import-sql` 在全新数据目录中工作，可导入旧库 SQL 或本系统的 `library.sql`。

```bat
start.cmd --init-only
start.cmd --init-only --import-sql D:\backups\library.sql
```

新增迁移使用连续编号和小写英文文件名，例如 `database/migrations/005_example.sql`。文件开头使用 `SET NAMES utf8mb4;`，每个 SQL 语句的分隔符写在行尾。多语句过程和触发器可使用 `DELIMITER $$`。已应用文件保留原内容。

MySQL DDL 会隐式提交。版本的 `applied_at` 为空时，脚本保留现场并阻止继续升级。先读取报错中的版本和语句序号，再在独立实例恢复迁移前备份并确认数据。对格式异常的旧数据，处理报错给出的字段所在行或规则值后重新执行迁移。

## 现场更新数据库对象

系统运行期间，在另一终端编辑 [数据库对象目录](../database/objects/README.md) 下的一个视图、函数或存储过程 SQL 文件，并从项目根目录执行相应命令。

```powershell
.venv\Scripts\python.exe -m scripts.db_objects view v_copy_status
.venv\Scripts\python.exe -m scripts.db_objects procedure sp_borrow
.venv\Scripts\python.exe -m scripts.db_objects function fn_overdue_days --db-port 3318
```

脚本使用项目 MySQL 的本地维护账号和数据库端口，核对实例数据目录，对同一个对象执行 DDL。Web、API 和 MySQL 进程保持运行，业务表数据和迁移记录保留。默认端口可由 `LIBRARY_DB_PORT` 指定。对象文件须保留 `SET NAMES utf8mb4;`、所选对象的单条 `CREATE` 和所需的 `DELIMITER`。

- 视图使用 `CREATE OR REPLACE`。函数和过程需要先删除再重建，两条 DDL 之间存在短暂的调用窗口。演示时在该对象空闲时执行，完成后再提交相关请求。服务角色的过程执行权限会重新授予。
- 原定义保存到 `.local/object-backups/`。视图替换失败时保留旧视图，函数或过程重建失败时会尝试恢复原定义，结果以命令输出为准。
- 快速更新只作用于选中的本地实例。编辑前留一份原 SQL。撤销现场修改时，把原 SQL 放回同一文件，重新执行上面对应的命令，沿用原端口。正式修改追加新的版本迁移，并同步更新对象文件。表和触发器的结构修改通过版本迁移执行。

## 备份与时间点恢复

项目启动器启用 ROW binlog，文件位于 `.local/mysql/library-bin.*`。应用运行时可从另一个终端导出 `library` 的一致性逻辑快照。快照包含业务数据、视图、存储过程、函数、触发器、事件定义和迁移历史。角色授权由启动器重建，应用用户及其密码哈希随数据库恢复。执行备份期间暂停结构变更。

```powershell
.venv\Scripts\python.exe -m scripts.backup create
.venv\Scripts\python.exe -m scripts.backup archive .local\backups\<备份目录>
.venv\Scripts\python.exe -m scripts.backup verify .local\backups\<备份目录>
```

`manifest.json` 记录源实例 UUID、快照校验和以及 binlog 起始坐标。`archive` 轮换日志并复制已关闭的日志文件。应在日志过期前归档，从快照坐标到目标坐标保留连续文件。快照和归档包含业务数据，请按数据库文件管理。

时间点恢复使用已确认的最后文件名和事务边界位置。可通过 `mysqlbinlog --base64-output=DECODE-ROWS -vv` 查看目标事件及 `# at` 位置。下面命令在临时数据目录加载快照，按位置回放并查询恢复后的视图。

```powershell
.venv\Scripts\python.exe -m scripts.backup verify .local\backups\<备份目录> --stop-file library-bin.000002 --stop-position 12345
```

恢复验证在独立实例运行，结果输出到终端。真实恢复时先完成隔离校验，再在新目录导入经验证的备份。部署切换由运维操作决定。

## 日志

开发日志位于 `logs/mysql.log`、`logs/backend.log` 和 `logs/frontend.log`。隔离测试日志在 `logs/test-runs/`，性能产物在 `logs/benchmark/`。`.local/` 包含数据库、账号密码、备份和临时实例目录，均由 Git 忽略。
