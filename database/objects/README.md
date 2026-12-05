# 数据库对象速查

每个 SQL 文件对应一个当前对象。表定义取自应用 000–004 后的 `SHOW CREATE TABLE`，包含后加的约束、索引及生成列。已有库和新库都按[版本迁移](../../docs/development.md#版本迁移)管理。答辩现场可按名称更新[视图、函数或存储过程](../../docs/development.md#现场更新数据库对象)。

## 表

| 对象                                              | 用途                         | 引入或修改版本                         |
|---------------------------------------------------|------------------------------|----------------------------------------|
| [users](tables/users.sql)                         | 账号、权限角色、登录版本     | 000、001                               |
| [categories](tables/categories.sql)               | 图书分类                     | 000、001                               |
| [books](tables/books.sql)                         | 书目和检索索引               | 000、001、004                          |
| [book_copies](tables/book_copies.sql)             | 实体馆藏、条码和流通状态     | 000、001                               |
| [borrowing_rules](tables/borrowing_rules.sql)     | 当前借阅、续借规则           | 000、001                               |
| [loans](tables/loans.sql)                         | 借阅历史及唯一的单册在借记录 | 000、001                               |
| [reservations](tables/reservations.sql)           | 预约历史和待处理队列         | 001                                    |
| [audit_logs](tables/audit_logs.sql)               | 数据变更审计快照             | 003                                    |
| [schema_migrations](tables/schema_migrations.sql) | 版本、校验和与执行时间       | [migrate.py](../../scripts/migrate.py) |

[字段、默认值和约束见数据库字典。](../../docs/data-dictionary.md)

## 视图与函数

| 对象                                             | 用途                                 | 依赖                                                        |
|--------------------------------------------------|--------------------------------------|-------------------------------------------------------------|
| [v_copy_status](views/v_copy_status.sql)         | 按单册状态、借阅、书目停用计算可用性 | `book_copies`、`books`、`loans`                             |
| [v_loan_details](views/v_loan_details.sql)       | 借阅历史、状态和逾期天数             | `loans`、`users`、`books`、`book_copies`、`fn_overdue_days` |
| [v_current_loans](views/v_current_loans.sql)     | 仅显示未归还记录                     | `v_loan_details`                                            |
| [fn_overdue_days](functions/fn_overdue_days.sql) | 逾期时长按 24 小时向上取整           | 应还时间、实际归还或查询时间                                |

## 存储过程

| 对象                                                          | 执行内容                                                 |
|---------------------------------------------------------------|----------------------------------------------------------|
| [sp_borrow](procedures/sp_borrow.sql)                         | 检查额度、单册状态和预约队首，借出时一并兑现预约         |
| [sp_return](procedures/sp_return.sql)                         | 归还借阅并释放单册的在借占位                             |
| [sp_renew](procedures/sp_renew.sql)                           | 检查续借次数、停用与逾期状态以及他人预约，从原应还日延长 |
| [sp_reserve](procedures/sp_reserve.sql)                       | 检查读者、书目和单册，登记预约                           |
| [sp_cancel_reservation](procedures/sp_cancel_reservation.sql) | 检查归属，关闭待处理预约                                 |
| [sp_log_change](procedures/sp_log_change.sql)                 | 在业务事务中保存触发器提供的审计快照                     |

## 触发器

以下均为 `AFTER ... FOR EACH ROW`，调用 `sp_log_change`。新增保存 `after_data`，删除保存 `before_data`，修改保存两份快照。账号修改只记录是否更换密码，不保存密码哈希。

| 表              | 新增                                                | 修改                                                | 删除                                                |
|-----------------|-----------------------------------------------------|-----------------------------------------------------|-----------------------------------------------------|
| users           | [INSERT](triggers/audit_users_insert.sql)           | [UPDATE](triggers/audit_users_update.sql)           | [DELETE](triggers/audit_users_delete.sql)           |
| categories      | [INSERT](triggers/audit_categories_insert.sql)      | [UPDATE](triggers/audit_categories_update.sql)      | [DELETE](triggers/audit_categories_delete.sql)      |
| books           | [INSERT](triggers/audit_books_insert.sql)           | [UPDATE](triggers/audit_books_update.sql)           | [DELETE](triggers/audit_books_delete.sql)           |
| book_copies     | [INSERT](triggers/audit_book_copies_insert.sql)     | [UPDATE](triggers/audit_book_copies_update.sql)     | [DELETE](triggers/audit_book_copies_delete.sql)     |
| borrowing_rules | [INSERT](triggers/audit_borrowing_rules_insert.sql) | [UPDATE](triggers/audit_borrowing_rules_update.sql) | [DELETE](triggers/audit_borrowing_rules_delete.sql) |
| loans           | [INSERT](triggers/audit_loans_insert.sql)           | [UPDATE](triggers/audit_loans_update.sql)           | [DELETE](triggers/audit_loans_delete.sql)           |
| reservations    | [INSERT](triggers/audit_reservations_insert.sql)    | [UPDATE](triggers/audit_reservations_update.sql)    | [DELETE](triggers/audit_reservations_delete.sql)    |
