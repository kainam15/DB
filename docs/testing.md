# 测试与验收

## 隔离验收

在项目根目录运行，依赖由 `setup.cmd` 安装。测试创建随机回环端口和独立 MySQL 数据目录，结束后关闭实例并清理临时数据。日志保留在 `logs/test-runs/`。

```powershell
.venv\Scripts\python.exe -u tests/run.py
.venv\Scripts\python.exe -u tests/run.py --recovery
npm --prefix frontend run build
```

| 范围 | 验证内容 |
| --- | --- |
| 版本和数据完整性 | 接管旧版本，比较旧账号、书目、馆藏及借阅，验证重复运行和校验和异常 |
| MySQL 角色与约束 | 运行账号可读取视图、执行流通过程，实验账号可查询书目、使用临时表，越权 SQL 被拒绝 |
| 并发 | 不同读者抢同一单册，同一读者跨书目争抢借阅额度，两次并发归还只成功一次 |
| 原子性与可靠性 | 预约兑现前故障注入，检查借阅、预约和审计回滚。制造 InnoDB 死锁和锁超时，验证重试次数 |
| 隔离级别 | 验证 `READ UNCOMMITTED` 脏读、`READ COMMITTED` 读已提交变化、`REPEATABLE READ` 快照和 `SERIALIZABLE` 读锁 |
| 业务 API | 分类、书目、单册、读者、搜索、续借、预约顺位、分页和排序，管理员审计与统计 |
| 恢复 | `--recovery` 在两个独立 MySQL 实例中分别验证全量恢复和跨文件 binlog 回放，逐表比较并执行恢复后的过程和视图 |

可加入 `--drivers` 运行 [ODBC 和 JDBC 实验](../tests/driver_experiments.md)。GitHub Actions 使用 Windows runner、固定 MySQL 8.0.46 和独立测试库，执行前端构建、恢复、驱动和千级 Benchmark。Windows runner 已切换至 MySQL 8.4，工作流单独准备项目所需的 8.0 版本。 [runner-images #14818](https://github.com/actions/runner-images/issues/14818)

百万级数据测量使用 [性能报告](performance.md) 中的命令。

## 已启动演示库的 Smoke

下列命令连接 `http://127.0.0.1:8000/api`，执行借还并写入独有书目与借阅历史。请用于演示库。若使用其他端口或新演示密码，设置 `LIBRARY_TEST_BASE` 或 `DEMO_PASSWORD`。

```powershell
py -3.11 tests/smoke.py
```

## 答辩流程

1. 读者 `student` 登录，检索《计算机网络》并提交预约。在预约记录查看队首位置。
2. 管理员为该读者借出一册，验证预约已完成和在架数量减少。再次借出同一本实体馆藏会失败。
3. 切回 `student`，按未归还状态筛选并续借，检查应还日期及续借次数。
4. 管理员归还图书，在审计日志展开借出、续借和归还的快照，并查看流通统计。
5. 展示生成列、外键、唯一约束、存储过程，以及 `EXPLAIN ANALYZE` 的百万级书目索引对比。
