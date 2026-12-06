# 数据库设计

读者检索书目、预约实体馆藏、查看自己的借阅和续借。管理员管理书目、分类、馆藏和读者，办理借还，调整规则并检查流通统计与审计日志。

## E-R 图

```mermaid
erDiagram
    categories ||--o{ books : classifies
    books ||--o{ book_copies : contains
    users ||--o{ loans : borrows
    book_copies ||--o{ loans : records
    users ||--o{ reservations : places
    books ||--o{ reservations : queues

    users {
        int id PK
        varchar username UK
        varchar name
        varchar password_hash
        enum role
        bool is_active
        int auth_version
    }
    categories {
        int id PK
        varchar name UK
    }
    books {
        int id PK
        varchar isbn UK
        varchar title
        varchar author
        varchar publisher
        int category_id FK
        bool is_active
    }
    book_copies {
        int id PK
        int book_id FK
        varchar barcode UK
        varchar location
        enum inventory_status
    }
    loans {
        int id PK
        int user_id FK
        int copy_id FK
        datetime borrowed_at
        datetime due_at
        datetime returned_at
        int renewal_count
        int active_copy_id UK
    }
    reservations {
        int id PK
        int user_id FK
        int book_id FK
        datetime created_at
        datetime closed_at
        enum status
        int waiting_slot
    }
    borrowing_rules {
        int id PK
        int max_books
        int loan_days
        int max_renewals
    }
    audit_logs {
        bigint id PK
        datetime changed_at
        varchar table_name
        int row_id
        enum action
        int actor_id
        varchar db_account
        json before_data
        json after_data
    }
    schema_migrations {
        char version PK
        char checksum
        datetime applied_at
    }
```

`audit_logs.actor_id` 和实体编号作为事件中的历史标识保留。审计记录允许数据库会话没有应用账号，删除对象后的快照仍可查询。

## 关系约束与范式

| 关系                | 候选键           | 约束与函数依赖                                                                                           |
|---------------------|------------------|----------------------------------------------------------------------------------------------------------|
| `users`             | `id`、`username` | 候选键决定姓名、角色、凭据和启停状态。停用、重新启用或重置密码更新会话版本                               |
| `categories`        | `id`、`name`     | 分类名唯一，分类被书目引用时受外键约束                                                                   |
| `books`             | `id`、`isbn`     | 书名、作者、出版社、分类编号及启停状态依赖书目键。分类名称保存在分类表                                   |
| `book_copies`       | `id`、`barcode`  | 所属书目、存放位置和流通状态由单册键决定                                                                 |
| `loans`             | `id`             | 借阅人、单册、三个时间戳和续借次数由借阅键决定。应还时间至少等于借出时间，实还时间有值时至少等于借出时间 |
| `reservations`      | `id`             | 读者、书目、状态和时间由预约键决定。关闭时间与预约状态一致                                               |
| `borrowing_rules`   | `id`             | 单条规则由 `id=1` 标识，借阅上限 1–100，借期 1–365 天，续借上限 0–10 次                                  |
| `audit_logs`        | `id`             | 时间、对象、身份及快照依赖单次事件键，同一对象可有多次事件                                               |
| `schema_migrations` | `version`        | 迁移校验和及应用时间依赖版本键                                                                           |

在业务规则定义的函数依赖下，基础关系的决定因素是候选键。借阅关系引用读者和单册键，姓名、书名、分类名通过关联获取。这样可避免从借阅主键经书目或读者编号传递决定重复的描述性字段。去掉下面两个物理生成列后，结构化业务关系满足 3NF 和 BCNF。

- `loans.active_copy_id` 由 `(copy_id, returned_at)` 计算。未归还时等于单册 ID，归还后为 `NULL`。MySQL 唯一索引允许多个空值，这使同一单册最多有一条有效借阅。
- `reservations.waiting_slot` 由 `status` 计算。等待中取 `1`，已完成和已取消取 `NULL`。唯一键 `(user_id, book_id, waiting_slot)` 约束同一读者对同一书目最多排队一次。

按物理列分析，这两个决定因素无法唯一标识完整历史中的记录，因此对应生成列是严格 BCNF 的例外。审计 JSON 是事件快照，表中结构化的事件身份与时间独立于快照内容。聚合和展示字段由视图或查询产生。

## 流通、库存与审计

- 应用采用 API → Service → SQLAlchemy → MySQL 的分层方式。[circulation.py](../backend/services/circulation.py) 负责借还、续借和预约，`database.write` 统一事务边界和异常回滚。常用锁序为读者、书目、单册、借阅或预约行；死锁或锁超时整笔事务最多尝试三次。
- 借阅检查读者启用状态、上限、单册状态和预约队首。预约按书目和入队 ID 先后排序，借出给队首时同事务完成预约。读者可取消自己的预约，管理员可取消任何待处理预约。停用存在待处理预约的书目或读者前，需要先处理相应预约。
- 初始规则每笔借阅可续借一次，每次从原应还时间延长当前借期。逾期、已归还、暂停流通或有其他读者等待预约的记录无法续借。
- 停用书目会从读者检索隐藏并暂停新借阅，管理员仍可归还。标记遗失会暂停单册流通，未结束借阅保留。报废前应先归还，报废后的单册保留历史。无馆藏和预约引用的书目可删除。
- `v_loan_details` 提供历史及逾期天数，`v_current_loans` 投影未归还记录，`v_copy_status` 提供馆藏流通状态。API 使用借阅和馆藏视图。逾期天数由视图中的内置 SQL 表达式计算，以应还时间为基准，到实际归还或查询时点，超过部分按 24 小时向上取整；不调用自定义函数。
- 七类业务表的 API 写操作由 [audit.py](../backend/services/audit.py) 显式写入 `audit_logs`，记录应用账号、数据库会话及前后快照，凭据仅记录是否更改。业务事务回滚时审计同步回滚。维护账号直接执行的临时 SQL 不会自动产生应用审计；项目演示数据脚本和账号初始化显式记录审计。

- 版本 005 移除历史存储过程、函数和审计触发器，保留表、主外键、唯一索引、生成列和已有业务及审计数据。服务账号仅获得所需列的 DML 与审计追加权限，禁止修改或删除审计记录。迁移前由启动器备份，必须在应用停止期间完成升级。

## 查询口径

- 在架数来自可流通且当前未借出的单册，馆藏数统计所有实体记录。预约顺位决定下一笔借阅的办理资格。
- 热门图书按选定借出日期区间内的借阅次数取前十。区间逾期率用区间内逾期过的笔数除以该区间借阅数，计算包括已逾期归还和当前逾期。
- 馆藏利用率使用查询时点的活跃书目和流通单册，计算实际借出册数除以可流通馆藏总数。分母为零时返回 0。
- 借阅记录支持状态、关键词、读者、借出日期区间、排序和分页。保留 `/api/loans` 的列表响应，传入 `page` 时返回 `items`、`total`、`page` 和 `size`。

## 设计参考

- 迁移历史采用固定版本和校验和，接管旧库时先验证基线。参考 [Flyway 校验实现](https://github.com/flyway/flyway/blob/main/flyway-core/src/main/java/org/flywaydb/core/internal/info/MigrationInfoImpl.java)、[Alembic 基线方案](https://github.com/sqlalchemy/alembic/blob/main/docs/build/cookbook.rst)和 [MySQL 约束 DDL Issue](https://github.com/sqlalchemy/alembic/issues/699)。
- 流通规则保留书目与实体单册区分，并将其他读者预约纳入续借资格。参考 [Koha 流通代码](https://github.com/Koha-Community/Koha/blob/main/circ/circulation.pl)和 [Koha 的续借与审计变更](https://github.com/Koha-Community/Koha/blob/main/misc/release_notes/release_notes_25_11_00.md)。
- 锁顺序和事务重试遵循 [InnoDB 死锁处理](https://dev.mysql.com/doc/refman/8.0/en/innodb-deadlocks-handling.html)。
