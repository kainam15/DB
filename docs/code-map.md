# 答辩代码地图

从页面动作找到 API、SQL 对象和隔离测试。API 路径统一加 `/api` 前缀。`tests/run.py --suite <名称>` 在独立 MySQL 实例运行下表对应范围，完整命令见[测试与验收](testing.md)。

| 业务 | 前端 | FastAPI | MySQL | 验证 |
| --- | --- | --- | --- | --- |
| 登录、退出、重载保留会话 | [LoginPage.vue](../frontend/src/pages/LoginPage.vue)、[App.vue](../frontend/src/App.vue)、[api.js](../frontend/src/api.js) | [auth.py](../backend/auth.py) 的 `login`、`current_user`，`POST /login` | [users](../database/objects/tables/users.sql) 的 `role`、`is_active`、`auth_version` | `smoke`、`readers`、[reload](../tests/reload_checks.py)、[热重载验收](testing.md#热重载验收) |
| 图书检索和书目分页 | [BooksPage.vue](../frontend/src/pages/BooksPage.vue)、[CatalogPage.vue](../frontend/src/pages/CatalogPage.vue)、[PageNav.vue](../frontend/src/components/PageNav.vue) | [books.py](../backend/books.py) 的 `list_books`、[search.py](../backend/search.py) 的 `build_book_search_query`，`GET /books` | [books](../database/objects/tables/books.sql) 的唯一、前缀及全文索引，[v_copy_status](../database/objects/views/v_copy_status.sql) | [catalog](../tests/api_checks/catalog.py) |
| 书目新增、编辑、启停、删除 | [BookEditor.vue](../frontend/src/components/catalog/BookEditor.vue) | [books.py](../backend/books.py)，`/books`、`/books/{id}/status` | [books](../database/objects/tables/books.sql)、[reservations](../database/objects/tables/reservations.sql) | `catalog`、`circulation` |
| 分类管理 | [CategoryManager.vue](../frontend/src/components/catalog/CategoryManager.vue) | [categories.py](../backend/categories.py)，`/categories` | [categories](../database/objects/tables/categories.sql) 和书目外键 | `catalog` |
| 馆藏管理 | [CopyManager.vue](../frontend/src/components/catalog/CopyManager.vue) | [copies.py](../backend/copies.py)，`/copies` | [book_copies](../database/objects/tables/book_copies.sql)、[v_copy_status](../database/objects/views/v_copy_status.sql) | `catalog`、`circulation` |
| 借出、归还、续借 | [LoansPage.vue](../frontend/src/pages/LoansPage.vue) | [loans.py](../backend/loans.py) 的 `borrow_copy`、`return_loan`、`renew_loan` | [sp_borrow](../database/objects/procedures/sp_borrow.sql)、[sp_return](../database/objects/procedures/sp_return.sql)、[sp_renew](../database/objects/procedures/sp_renew.sql)、[loans](../database/objects/tables/loans.sql) | [circulation](../tests/api_checks/circulation.py)、[transactions](../tests/db_checks/transactions.py)、[smoke](../tests/smoke.py) |
| 借阅记录、条件排序和逾期 | [LoansPage.vue](../frontend/src/pages/LoansPage.vue) | [loans.py](../backend/loans.py) 的 `list_loans`，`GET /loans` | [v_current_loans](../database/objects/views/v_current_loans.sql)、[v_loan_details](../database/objects/views/v_loan_details.sql)、[fn_overdue_days](../database/objects/functions/fn_overdue_days.sql) | `circulation`、`migration` |
| 预约、队列和取消 | [BooksPage.vue](../frontend/src/pages/BooksPage.vue)、[ReservationsPage.vue](../frontend/src/pages/ReservationsPage.vue) | [reservations.py](../backend/reservations.py)，`/reservations` | [reservations](../database/objects/tables/reservations.sql)、[sp_reserve](../database/objects/procedures/sp_reserve.sql)、[sp_cancel_reservation](../database/objects/procedures/sp_cancel_reservation.sql) | `circulation` |
| 读者创建、改密、停用 | [ReadersPage.vue](../frontend/src/pages/ReadersPage.vue) | [readers.py](../backend/readers.py)、[passwords.py](../backend/passwords.py)，`/readers` | [users](../database/objects/tables/users.sql)、[audit_users_update](../database/objects/triggers/audit_users_update.sql) | [readers](../tests/api_checks/readers.py)、`circulation` |
| 借阅规则配置 | [RulesPage.vue](../frontend/src/pages/RulesPage.vue) | [rules.py](../backend/rules.py)，`GET/PUT /rules` | [borrowing_rules](../database/objects/tables/borrowing_rules.sql)，`sp_borrow` 及 `sp_renew` 运行时读取 | `circulation` |
| 流通统计 | [StatsPage.vue](../frontend/src/pages/StatsPage.vue) | [reports.py](../backend/reports.py) 的 `get_circulation_statistics`，`GET /stats` | `v_loan_details`、`v_copy_status` | [reports](../tests/api_checks/reports.py) |
| 审计 | [AuditPage.vue](../frontend/src/pages/AuditPage.vue) | [reports.py](../backend/reports.py) 的 `list_audit_logs`、[database.py](../backend/database.py) 的 `actor_context` | [audit_logs](../database/objects/tables/audit_logs.sql)、[sp_log_change](../database/objects/procedures/sp_log_change.sql)、[触发器](../database/objects/README.md#触发器) | `reports`、`readers`、`transactions` |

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
