# 答辩代码地图

从页面动作找到 API、SQL 对象和隔离测试。API 路径统一加 `/api` 前缀。`tests/run.py --suite <名称>` 在独立 MySQL 实例运行下表对应范围，完整命令见[测试与验收](testing.md)。

| 业务                       | 前端                                                                                                                                                                  | FastAPI                                                                                                                       | MySQL                                                                                                                                                                                                                        | 验证                                                                                                                              |
|----------------------------|-----------------------------------------------------------------------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------------------------------------------|
| 登录、退出、重载保留会话   | [LoginPage.vue](../frontend/src/pages/LoginPage.vue)、[App.vue](../frontend/src/App.vue)、[api.js](../frontend/src/api.js)                                            | [auth.py](../backend/auth.py) 的 `login`、`current_user`，`POST /login`                                                       | [users](../database/objects/tables/users.sql) 的 `role`、`is_active`、`auth_version`                                                                                                                                         | `smoke`、`readers`、[reload](../tests/reload_checks.py)、[热重载验收](testing.md#热重载验收)                                      |
| 图书检索和书目分页         | [BooksPage.vue](../frontend/src/pages/BooksPage.vue)、[CatalogPage.vue](../frontend/src/pages/CatalogPage.vue)、[PageNav.vue](../frontend/src/components/PageNav.vue) | [books.py](../backend/books.py) 的 `list_books`、[search.py](../backend/search.py) 的 `build_book_search_query`，`GET /books` | [books](../database/objects/tables/books.sql) 的唯一、前缀及全文索引，[v_copy_status](../database/objects/views/v_copy_status.sql)                                                                                           | [catalog](../tests/api_checks/catalog.py)                                                                                         |
| 书目新增、编辑、启停、删除 | [BookEditor.vue](../frontend/src/components/catalog/BookEditor.vue)                                                                                                   | [books.py](../backend/books.py)，`/books`、`/books/{id}/status`                                                               | [books](../database/objects/tables/books.sql)、[reservations](../database/objects/tables/reservations.sql)                                                                                                                   | `catalog`、`circulation`                                                                                                          |
| 分类管理                   | [CategoryManager.vue](../frontend/src/components/catalog/CategoryManager.vue)                                                                                         | [categories.py](../backend/categories.py)，`/categories`                                                                      | [categories](../database/objects/tables/categories.sql) 和书目外键                                                                                                                                                           | `catalog`                                                                                                                         |
| 馆藏管理                   | [CopyManager.vue](../frontend/src/components/catalog/CopyManager.vue)                                                                                                 | [copies.py](../backend/copies.py)，`/copies`                                                                                  | [book_copies](../database/objects/tables/book_copies.sql)、[v_copy_status](../database/objects/views/v_copy_status.sql)                                                                                                      | `catalog`、`circulation`                                                                                                          |
| 借出、归还、续借           | [LoansPage.vue](../frontend/src/pages/LoansPage.vue)                                                                                                                  | [loans.py](../backend/loans.py) 的 `borrow_copy`、`return_loan`、`renew_loan`                                                 | [sp_borrow](../database/objects/procedures/sp_borrow.sql)、[sp_return](../database/objects/procedures/sp_return.sql)、[sp_renew](../database/objects/procedures/sp_renew.sql)、[loans](../database/objects/tables/loans.sql) | [circulation](../tests/api_checks/circulation.py)、[transactions](../tests/db_checks/transactions.py)、[smoke](../tests/smoke.py) |
| 借阅记录、条件排序和逾期   | [LoansPage.vue](../frontend/src/pages/LoansPage.vue)                                                                                                                  | [loans.py](../backend/loans.py) 的 `list_loans`，`GET /loans`                                                                 | [v_current_loans](../database/objects/views/v_current_loans.sql)、[v_loan_details](../database/objects/views/v_loan_details.sql)、[fn_overdue_days](../database/objects/functions/fn_overdue_days.sql)                       | `circulation`、`migration`                                                                                                        |
| 预约、队列和取消           | [BooksPage.vue](../frontend/src/pages/BooksPage.vue)、[ReservationsPage.vue](../frontend/src/pages/ReservationsPage.vue)                                              | [reservations.py](../backend/reservations.py)，`/reservations`                                                                | [reservations](../database/objects/tables/reservations.sql)、[sp_reserve](../database/objects/procedures/sp_reserve.sql)、[sp_cancel_reservation](../database/objects/procedures/sp_cancel_reservation.sql)                  | `circulation`                                                                                                                     |
| 读者创建、改密、停用       | [ReadersPage.vue](../frontend/src/pages/ReadersPage.vue)                                                                                                              | [readers.py](../backend/readers.py)、[passwords.py](../backend/passwords.py)，`/readers`                                      | [users](../database/objects/tables/users.sql)、[audit_users_update](../database/objects/triggers/audit_users_update.sql)                                                                                                     | [readers](../tests/api_checks/readers.py)、`circulation`                                                                          |
| 借阅规则配置               | [RulesPage.vue](../frontend/src/pages/RulesPage.vue)                                                                                                                  | [rules.py](../backend/rules.py)，`GET/PUT /rules`                                                                             | [borrowing_rules](../database/objects/tables/borrowing_rules.sql)，`sp_borrow` 及 `sp_renew` 运行时读取                                                                                                                      | `circulation`                                                                                                                     |
| 流通统计                   | [StatsPage.vue](../frontend/src/pages/StatsPage.vue)                                                                                                                  | [reports.py](../backend/reports.py) 的 `get_circulation_statistics`，`GET /stats`                                             | `v_loan_details`、`v_copy_status`                                                                                                                                                                                            | [reports](../tests/api_checks/reports.py)                                                                                         |
| 审计                       | [AuditPage.vue](../frontend/src/pages/AuditPage.vue)                                                                                                                  | [reports.py](../backend/reports.py) 的 `list_audit_logs`、[database.py](../backend/database.py) 的 `actor_context`            | [audit_logs](../database/objects/tables/audit_logs.sql)、[sp_log_change](../database/objects/procedures/sp_log_change.sql)、[触发器](../database/objects/README.md#触发器)                                                   | `reports`、`readers`、`transactions`                                                                                              |

## 第一次阅读：先跑通一条业务链

不用从每个 import 开始读。先按下面顺序理解页面、接口、SQL 和返回值，再查上面的功能地图。

1. [App.vue](../frontend/src/App.vue)：菜单决定显示哪个页面，登录信息与 API 由根组件传给各页面。
2. [api.js](../frontend/src/api.js)：将页面传入的路径加上 /api 前缀，附上登录令牌，通过 fetch 发送 HTTP 请求。
3. [app.py](../backend/app.py)：将各模块的 router 挂载到 /api 下。每个 @router.get/post/put/patch/delete 对应一个 HTTP 方法与路径。
4. [auth.py](../backend/auth.py) 与 [schemas.py](../backend/schemas.py)：分别负责身份权限检查和请求数据校验。Depends 是 FastAPI 的依赖注入，data.model_dump() 将模型转换为字典。
5. [database.py](../backend/database.py)：engine 是连接池入口；rows 返回多行字典列表，one 返回第一行或 None。SQL 中 :id 等是绑定参数。write 管理普通写入事务与审计上下文；call_procedure 调用自行管理事务的存储过程，并将业务错误映射为 HTTP 响应。
6. [database/objects](../database/objects/README.md)：表保存实际数据，视图封装查询和动态状态，函数计算逾期天数，过程执行业务规则，触发器自动记录审计信息。

### 示例：点击「办理借书」

| 顺序 | 在哪里找                                                      | 发生什么                                                            |
|------|---------------------------------------------------------------|---------------------------------------------------------------------|
| 1    | [LoansPage.vue](../frontend/src/pages/LoansPage.vue) 的 lend  | 将表单中的 user_id、copy_id 作为请求体                              |
| 2    | [api.js](../frontend/src/api.js) 的 createApi                 | POST /api/loans，附上登录令牌                                       |
| 3    | [loans.py](../backend/loans.py) 的 borrow_copy                | 校验 Borrow 模型和管理员身份，调用 sp_borrow                        |
| 4    | [sp_borrow.sql](../database/objects/procedures/sp_borrow.sql) | 锁定相关记录，检查读者、馆藏、额度和预约队首，插入 loans 并兑现预约 |
| 5    | loans 表、审计触发器、v_copy_status 视图                      | 保存借阅与审计；视图由未归还记录计算馆藏状态                        |
| 6    | LoansPage.vue                                                 | 成功后刷新馆藏和借阅列表；失败时显示错误                            |

注意：books 是书目，book_copies 才是实体单册；loans 对应单册，reservations 对应书目。借出时不是简单地修改一本书的 status，而是新增借阅记录，视图根据实际记录计算可借状态。

### 老师要求修改时从哪里入手

| 修改要求                       | 首选入口                                                             |
|--------------------------------|----------------------------------------------------------------------|
| 每人最多借几本、借期、续借次数 | 管理员借阅规则页面；当前值保存在 borrowing_rules                     |
| 修改字段允许范围               | schemas.py、frontend/src/validation.js（适用的前端限制）及数据库约束 |
| 修改续借或预约资格             | sp_renew.sql、sp_reserve.sql，必要时同步 errors.py 的错误提示        |
| 修改列表字段、查询条件和排序   | 对应前端页面和后端 GET 路由；若字段来自视图，再检查对应视图          |
| 修改中文按钮、菜单、样式       | 对应 Vue 页面、App.vue、style.css                                    |
| 修改借阅状态或逾期算法         | v_loan_details.sql、v_copy_status.sql、fn_overdue_days.sql           |

Python 和 Vue 保存后由开发启动器热重载。SQL 对象文件保存后不会自动更新已运行的 MySQL；功能性修改应参照下方现场更新命令。已经应用的迁移脚本不能直接修改，否则校验和可能不一致。仅修改注释无须更新数据库。


## 现场修改入口

- 管理端调用 `GET /api/books?page=1&size=20`，响应包含 `items`、`total`、`page` 和 `size`。省略 `page` 时，接口仍用 `limit`、`offset` 并返回列表。[list_books](../backend/books.py)
- 调某个表单的字段和提示，先找该页面或组件，再核对请求约束和字段定义。[schemas.py](../backend/schemas.py) · [数据库字典](data-dictionary.md)
- 调借阅数量、天数或续借次数，打开管理员的「借阅规则」。规则的初始值在 SQL 中，借出和续借使用表中的现行值。[default-rules.sql](../database/default-rules.sql) · [borrowing_rules](../database/objects/tables/borrowing_rules.sql)
- 改借还判断或视图计算，修改对应对象文件并按名称更新。迁移、角色和恢复脚本分别有隔离测试。[数据库对象速查](../database/objects/README.md) · [现场更新命令](development.md#现场更新数据库对象)
- 根据页面提示定位错误时，沿 API 响应找到数据库错误码或过程的 `SIGNAL`。[错误映射](error-handling.md)

## 实现参考

- FastAPI 的多文件示例将业务路由交给 `APIRouter`，再由应用统一挂载。这里沿用同一个 `/api` 前缀和认证依赖。[FastAPI 示例](https://github.com/fastapi/fastapi/blob/master/docs/en/docs/tutorial/bigger-applications.md)
- Flyway 将可重设的对象定义和版本迁移分别保存。本项目沿用这个组织思路，根据 MySQL DDL 的提交方式实现单对象替换。[Flyway Repeatable Migrations](https://github.com/flyway/flyway/blob/main/documentation/Reference/Tutorials/Tutorial%20-%20Repeatable%20Migrations.md) · [MySQL 隐式提交](https://dev.mysql.com/doc/refman/8.0/en/implicit-commit.html)
- Element Plus 的当前页与总条数由分页数据驱动。[Element Plus 分页](https://github.com/element-plus/element-plus/blob/dev/docs/en-US/component/pagination.md)
- Vue HMR 的脚本变更可触发组件重建，浏览器标签页保存登录会话。[Vue HMR PR #849](https://github.com/vitejs/vite-plugin-vue/pull/849)
- Windows 的控制台 Ctrl+C 信号范围会影响 Uvicorn 重载和同控制台进程。项目启动器通过管道关闭 API 子进程，并向重载后的进程提供同一签名密钥。[Uvicorn 讨论 #2292](https://github.com/Kludex/uvicorn/discussions/2292) · [Uvicorn 管道方案 PR #3081](https://github.com/Kludex/uvicorn/pull/3081) · [Windows 控制台信号](https://learn.microsoft.com/en-us/windows/console/generateconsolectrlevent)
