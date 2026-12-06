# 数据库对象速查

每个 SQL 文件对应一个当前对象。表定义取自应用 000–005 后的 `SHOW CREATE TABLE`，包含后加的约束、索引及生成列。已有库和新库都按[版本迁移](../../docs/development.md#版本迁移)管理。答辩现场可按名称更新[视图](../../docs/development.md#现场更新数据库对象)。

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

## 视图

| 对象                                             | 用途                                 | 依赖                                                        |
|--------------------------------------------------|--------------------------------------|-------------------------------------------------------------|
| [v_copy_status](views/v_copy_status.sql)         | 按单册状态、借阅、书目停用计算可用性 | `book_copies`、`books`、`loans`                             |
| [v_loan_details](views/v_loan_details.sql)       | 借阅历史、状态和逾期天数             | `loans`、`users`、`books`、`book_copies` |
| [v_current_loans](views/v_current_loans.sql)     | 仅显示未归还记录                     | `v_loan_details`                                            |

## 历史存储程序

版本 005 移除了 6 个存储过程、1 个自定义函数及 21 个触发器。业务规则见 [Python 流通服务](../../backend/services/circulation.py)，审计见 [Python 审计服务](../../backend/services/audit.py)。历史 SQL 完整保留在 [002](../migrations/002_circulation.sql) 和 [003](../migrations/003_audit.sql)，不能修改已执行迁移。
