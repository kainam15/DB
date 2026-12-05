# 数据库字典

以下字段对应应用迁移 000–004 后的 MySQL 8.0 结构。表统一使用 InnoDB 和 `utf8mb4_0900_ai_ci`。表内「无」表示没有显式默认值，主键均为非空。`BOOLEAN` 在 MySQL 中显示为 `TINYINT(1)`。含「非空白」的字段至少包含一个非空白字符。

## users

| 字段          | 类型                   | 约束               | 默认值   | 业务含义                     |
|---------------|------------------------|--------------------|----------|------------------------------|
| id            | INT                    | 主键               | 自增     | 账号标识                     |
| username      | VARCHAR(60)            | 非空、非空白、唯一 | 无       | 登录名                       |
| name          | VARCHAR(80)            | 非空、非空白       | 无       | 页面及借阅历史显示的姓名     |
| password_hash | VARCHAR(255)           | 非空               | 无       | 密码哈希，不进入审计快照     |
| role          | ENUM('admin','reader') | 非空               | `reader` | 管理员或读者                 |
| is_active     | BOOLEAN                | 非空，只允许 0、1  | `TRUE`   | 停用后拒绝登录和新借阅、预约 |
| auth_version  | INT UNSIGNED           | 非空               | `0`      | 改密或启停时递增，旧令牌失效 |

## categories

| 字段 | 类型        | 约束               | 默认值 | 业务含义 |
|------|-------------|--------------------|--------|----------|
| id   | INT         | 主键               | 自增   | 分类标识 |
| name | VARCHAR(80) | 非空、非空白、唯一 | 无     | 分类名称 |

## books

| 字段        | 类型         | 约束                       | 默认值   | 业务含义                       |
|-------------|--------------|----------------------------|----------|--------------------------------|
| id          | INT          | 主键                       | 自增     | 一条书目对应零到多个实体馆藏   |
| isbn        | VARCHAR(20)  | 非空、非空白、唯一         | 无       | 书目编号，支持 ISBN 精确检索   |
| title       | VARCHAR(200) | 非空、非空白               | 无       | 书名，支持前缀和全文检索       |
| author      | VARCHAR(120) | 非空、非空白               | 无       | 作者，支持前缀和全文检索       |
| publisher   | VARCHAR(120) | 非空                       | 空字符串 | 出版社，可留空                 |
| category_id | INT          | 非空，外键 `categories.id` | 无       | 所属分类                       |
| is_active   | BOOLEAN      | 非空，只允许 0、1          | `TRUE`   | 是否对读者显示、允许借出或预约 |

`idx_title` 和 `idx_author` 用于前缀检索，`ft_books_title_author` 使用 `ngram` 做书名和作者的全文索引。

## book_copies

| 字段             | 类型                                 | 约束                  | 默认值        | 业务含义                                                |
|------------------|--------------------------------------|-----------------------|---------------|---------------------------------------------------------|
| id               | INT                                  | 主键                  | 自增          | 实体馆藏标识                                            |
| book_id          | INT                                  | 非空，外键 `books.id` | 无            | 所属书目                                                |
| barcode          | VARCHAR(50)                          | 非空、非空白、唯一    | 无            | 单册馆藏编号                                            |
| location         | VARCHAR(100)                         | 非空、非空白          | 无            | 存放位置                                                |
| inventory_status | ENUM('circulating','lost','retired') | 非空                  | `circulating` | 流通、遗失或报废。是否借出和在架由 `v_copy_status` 计算 |

## borrowing_rules

| 字段         | 类型 | 约束           | 默认值              | 业务含义                             |
|--------------|------|----------------|---------------------|--------------------------------------|
| id           | INT  | 主键，只允许 1 | 无                  | 唯一的规则记录                       |
| max_books    | INT  | 非空，1–100    | 无，新库初始化为 5  | 同一读者同时可借的最大册数           |
| loan_days    | INT  | 非空，1–365    | 无，新库初始化为 30 | 新借阅期限和每次续借延长的天数       |
| max_renewals | INT  | 非空，0–10     | `1`                 | 每笔借阅最多续借次数，0 表示禁用续借 |

初始化和当前设置分别来自[默认规则脚本](../database/default-rules.sql)及表中 `id=1` 的记录。借出、续借过程读取当前设置。既有借阅的应还时间在归还前可通过续借更新。

## loans

| 字段           | 类型     | 约束                         | 默认值                                | 业务含义                                 |
|----------------|----------|------------------------------|---------------------------------------|------------------------------------------|
| id             | INT      | 主键                         | 自增                                  | 借阅记录标识                             |
| user_id        | INT      | 非空，外键 `users.id`        | 无                                    | 借阅人                                   |
| copy_id        | INT      | 非空，外键 `book_copies.id`  | 无                                    | 借出的实体单册                           |
| borrowed_at    | DATETIME | 非空                         | `CURRENT_TIMESTAMP`                   | 借出时间                                 |
| due_at         | DATETIME | 非空，大于等于借出时间       | 无                                    | 应还时间                                 |
| returned_at    | DATETIME | 可空，填写时大于等于借出时间 | `NULL`                                | 实际归还时间                             |
| active_copy_id | INT      | 可空，STORED 生成列，唯一    | 未归还时为 `copy_id`，归还后为 `NULL` | 每册最多存在一条在借记录，归还后保留历史 |
| renewal_count  | INT      | 非空，0–10                   | `0`                                   | 已完成的续借次数                         |

`uq_active_copy(active_copy_id)` 以实体单册为单位限制重复借出。MySQL 唯一键允许多个 `NULL`，因此同一册可以保留多条已归还记录。`idx_user_return(user_id, returned_at)` 支持额度检查。`idx_loans_borrowed_at` 支持日期筛选和统计。

## reservations

| 字段         | 类型                                    | 约束                                         | 默认值                          | 业务含义                           |
|--------------|-----------------------------------------|----------------------------------------------|---------------------------------|------------------------------------|
| id           | INT                                     | 主键                                         | 自增                            | 预约标识，同一书目的队列按 id 排序 |
| user_id      | INT                                     | 非空，外键 `users.id`                        | 无                              | 发起预约的读者                     |
| book_id      | INT                                     | 非空，外键 `books.id`                        | 无                              | 预约书目                           |
| created_at   | DATETIME                                | 非空                                         | `CURRENT_TIMESTAMP`             | 预约发起时间                       |
| closed_at    | DATETIME                                | 等待时必须为空，结束时必填且大于等于创建时间 | `NULL`                          | 兑现或取消时间                     |
| status       | ENUM('waiting','fulfilled','cancelled') | 非空，与关闭时间联动                         | `waiting`                       | 排队中、已借出兑现、已取消         |
| waiting_slot | TINYINT                                 | 可空，STORED 生成列                          | `waiting` 时为 1，其余为 `NULL` | 待处理预约的唯一占位               |

`uq_reservation_waiting(user_id, book_id, waiting_slot)` 限制同一读者在同一书目最多有一条待处理预约。旧预约结束时释放占位，同一读者可再次预约该书目。`idx_reservation_queue(book_id, status, id)` 支持排队顺位及队首查询。

## audit_logs

| 字段        | 类型                             | 约束 | 默认值                 | 业务含义                            |
|-------------|----------------------------------|------|------------------------|-------------------------------------|
| id          | BIGINT                           | 主键 | 自增                   | 审计事件标识                        |
| changed_at  | DATETIME(6)                      | 非空 | `CURRENT_TIMESTAMP(6)` | 变更记录时间，精确到微秒            |
| table_name  | VARCHAR(32)                      | 非空 | 无                     | 变更所属业务表                      |
| row_id      | INT                              | 非空 | 无                     | 被变更的业务记录标识，保留删除历史  |
| action      | ENUM('insert','update','delete') | 非空 | 无                     | 新增、修改、删除                    |
| actor_id    | INT                              | 可空 | `NULL`                 | 应用操作者，直接执行 SQL 时可为空   |
| db_account  | VARCHAR(288)                     | 非空 | 无                     | MySQL `USER()` 返回的连接账号和主机 |
| before_data | JSON                             | 可空 | `NULL`                 | 修改或删除前的字段快照              |
| after_data  | JSON                             | 可空 | `NULL`                 | 新增或修改后的字段快照              |

索引分别按被变更的业务记录 `(table_name, row_id, id)` 和操作人 `(actor_id, id)` 查询。

## schema_migrations

| 字段       | 类型     | 约束 | 默认值 | 业务含义                           |
|------------|----------|------|--------|------------------------------------|
| version    | CHAR(3)  | 主键 | 无     | 三位迁移编号                       |
| checksum   | CHAR(64) | 非空 | 无     | 迁移源码的 SHA-256                 |
| applied_at | DATETIME | 可空 | `NULL` | 成功执行时间，为空表示迁移仍待确认 |

查看表 DDL、视图、存储程序和触发器。[数据库对象速查](../database/objects/README.md)
