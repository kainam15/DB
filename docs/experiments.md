# 教材实验与项目功能对应表

编号沿用项目已有的 7.1 和 7.2，其他实验按主题归纳。

| 实验主题               | 项目功能                                      | 源码和演示入口                                                                                            |
|------------------------|-----------------------------------------------|-----------------------------------------------------------------------------------------------------------|
| 概念及逻辑设计         | 书目、单册、读者、借阅、预约的 E-R 图和主外键 | [数据库设计](design.md)、[基线 SQL](../database/01-schema.sql)                                            |
| SQL 数据定义与完整性   | `CHECK`、唯一索引、外键，失败时保留业务数据   | [001 整体约束](../database/migrations/001_integrity.sql)、`tests/run.py`                                  |
| 连接、分组、筛选与排序 | 书目库存、流通排行榜、借阅分页                | [书目 API](../backend/books.py)、[报表 API](../backend/reports.py)、[借阅 API](../backend/loans.py)       |
| 视图、函数与存储过程   | 当前借阅、逾期天数、借还续约                  | [数据库对象速查](../database/objects/README.md)                                                           |
| 触发器、权限与审计     | 回滚一致的快照记录、管理员审计页面及最小权限  | [003 审计 SQL](../database/migrations/003_audit.sql)、[角色脚本](../scripts/provision.py)、`tests/run.py` |
| B-tree、联合和全文索引 | 图书检索、执行计划、不同规模性能              | [Benchmark](../scripts/benchmark.py)、[性能报告](performance.md)                                          |
| 事务、锁与隔离级别     | 并发借还、死锁有限重试、四种隔离级别          | [事务测试](../tests/db_checks/transactions.py)、[流通 API 测试](../tests/api_checks/circulation.py)       |
| 逻辑备份和恢复         | 完整快照、binlog 归档、时间点恢复             | [备份脚本](../scripts/backup.py)、`tests/run.py --recovery`                                               |
| 7.1 ODBC               | `pyodbc` 参数化查询和临时表 CRUD、提交、回滚  | [ODBC 实验](../tests/exp71_odbc.py)、`tests/driver_checks.py --only odbc`                                 |
| 7.2 JDBC               | `PreparedStatement`、`ResultSet`、提交、回滚  | [JDBC 实验](../tests/LibraryJdbc.java)、`tests/driver_checks.py --only jdbc`                              |