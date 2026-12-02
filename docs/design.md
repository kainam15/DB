# MVP 数据库设计

## 需求

读者查询书目及库存、查看自己的借阅历史；管理员录入书目、登记馆藏、办理借还书、查看所有借阅记录、修改借阅规则。

## E-R 图

```mermaid
erDiagram
 categories ||--o{ books : classifies
 books ||--o{ book_copies : contains
 users ||--o{ loans : borrows
 book_copies ||--o{ loans : records
```

borrowing_rules 是单行系统配置表。角色为 users.role 枚举；未单独建立角色表，因为 MVP 只提供固定两种角色。

## 关系模式

| 表              | 主键 | 外键及约束                                                            |
| --------------- | ---- | --------------------------------------------------------------------- |
| users           | id   | username UNIQUE，role 枚举                                            |
| categories      | id   | name UNIQUE                                                           |
| books           | id   | category_id → categories.id；isbn UNIQUE                             |
| book_copies     | id   | book_id → books.id；barcode UNIQUE                                   |
| loans           | id   | user_id → users.id；copy_id → book_copies.id；active_copy_id UNIQUE |
| borrowing_rules | id   | id=1，max_books>0，loan_days>0                                        |

库存和逾期状态从借阅记录推导，不额外存储易失的冗余字段。每本实体书的有效借阅记录最多一条。借还事务锁定读者和馆藏，异常时回滚。书目、分类、馆藏、借阅事实分表减少更新异常。

## 数据库实现要点

- categories 1:N books 1:N book_copies；users 1:N loans N:1 book_copies。
- ISBN 标识书目，barcode 标识实体馆藏；借阅状态由未归还记录推导，避免双写不一致。
- loans.active_copy_id 生成列的唯一索引从数据库层阻止重复借出；归还后为 NULL。
- 借阅/归还事务先锁读者再锁馆藏，检查上限、可用性后写入记录。
- 借阅期限、最大借书量通过 borrowing_rules 配置；应还日期在借阅时确定。
- v_current_loans 视图展示当前借阅、读者、馆藏与逾期状态。

## 功能范围与参考

管理员登录、读者登录、书目与馆藏入库、搜索、借还书、借阅历史、逾期、借阅规则。
预约、续借、注册、用户管理、图书编辑删除、统计报表留待下一阶段。
参考 Koha 和 Evergreen 的书目/单册/流通记录区分思想，未复制源码。

## 答辩演示

1. 管理员登录，查询《计算机网络》两本实体馆藏。
2. 为 student 借出一本，观察可借数量变化；再次借同一实体被拒绝。
3. 用 student 登录，验证只显示自己的借阅记录。
4. 管理员归还，查看库存恢复。
5. 修改 borrowing_rules 的借阅期限，展示新借阅应还时间。
6. 用 DBeaver 展示主外键、唯一索引、视图和多表连接。