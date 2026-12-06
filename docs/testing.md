# 测试与验收

## 隔离验收

在项目根目录运行，依赖由 `setup.cmd` 安装。测试创建随机回环端口和独立 MySQL 数据目录，结束后关闭实例并清理临时数据。日志保留在 `logs/test-runs/`。

```powershell
.venv\Scripts\python.exe -u tests/run.py
.venv\Scripts\python.exe -u tests/run.py --recovery
npm --prefix frontend run build
```

只验证某项业务时，可重复指定 `--suite`。

```powershell
.venv\Scripts\python.exe -u tests/run.py --suite catalog
.venv\Scripts\python.exe -u tests/run.py --suite circulation
.venv\Scripts\python.exe -u tests/run.py --suite circulation --suite transactions
.venv\Scripts\python.exe -u tests/run.py --suite objects
```

| 套件                  | 覆盖范围                                             |
|-----------------------|------------------------------------------------------|
| `migration`、`access` | 旧库接管、004→005 数据保留、校验和、表约束和 MySQL 角色                |
| `objects`             | 对象目录、无自定义过程/函数/触发器、在线视图替换及失败恢复     |
| `transactions`        | 并发、事务回滚、死锁重试和隔离级别                   |
| `smoke`               | 健康检查、权限、并发借还                             |
| `catalog`             | 分类、书目、馆藏、四种检索、大于 200 条的管理端分页  |
| `readers`             | 读者资料、改密、启停和旧令牌失效                     |
| `circulation`         | 借出、归还、续借、预约、借阅规则及记录分页           |
| `reports`             | 审计快照、操作者和流通统计                           |
| `reload`              | 修改隔离副本中的后端源码，验证新工作进程仍接受原令牌 |

| 范围             | 验证内容                                                                                                   |
|------------------|------------------------------------------------------------------------------------------------------------|
| 版本和数据完整性 | 接管旧版本，比较旧账号、书目、馆藏及借阅，验证重复运行和校验和异常                                         |
| MySQL 角色与约束 | 运行账号可读取视图、按列写入借阅及预约并追加审计，实验账号可查询书目、使用临时表，越权 SQL 被拒绝                          |
| 并发             | 不同读者抢同一单册，同一读者跨书目争抢借阅额度，两次并发归还只成功一次                                     |
| 原子性与可靠性   | 预约兑现前故障注入，检查借阅、预约和审计回滚。制造 InnoDB 死锁和锁超时，验证重试次数                       |
| 隔离级别         | 验证 `READ UNCOMMITTED` 脏读、`READ COMMITTED` 读已提交变化、`REPEATABLE READ` 快照和 `SERIALIZABLE` 读锁  |
| 业务 API         | 分类、书目、单册、读者、搜索、续借、预约顺位、分页和排序，管理员审计与统计                                 |
| 恢复             | `--recovery` 在两个独立 MySQL 实例中分别验证全量恢复和跨文件 binlog 回放，逐表比较并验证恢复后的应用服务和视图 |

可加入 `--drivers` 运行 [ODBC 和 JDBC 实验](../tests/driver_experiments.md)。GitHub Actions 使用 Windows runner、固定 MySQL 8.0.46 和独立测试库，执行前端构建、恢复、驱动和千级 Benchmark。Windows runner 已切换至 MySQL 8.4，工作流单独准备项目所需的 8.0 版本。 [runner-images #14818](https://github.com/actions/runner-images/issues/14818)

标签页、GET 缓存和百万级图书检索的复现命令见[性能报告](performance.md)。

## 已启动演示库的 Smoke

下列命令连接 `http://127.0.0.1:8000/api`，执行借还并写入独有书目与借阅历史。请用于演示库。若使用其他端口或新演示密码，设置 `LIBRARY_TEST_BASE` 或 `DEMO_PASSWORD`。

```powershell
py -3.11 tests/smoke.py
```

## 热重载验收

1. 使用 `start.cmd` 启动演示实例并登录。在 `CatalogPage.vue` 中临时修改一个提示，保存后确认 Vite 更新页面且仍然登录。
2. 临时修改 `backend/app.py` 的健康检查返回值，等待 `logs/backend.log` 出现新的服务器进程。回到原标签页发起书目请求，确认仍可查询。
3. 整页刷新，确认同一标签页能继续访问管理员页面。退出后再刷新，应显示登录页。
4. 恢复两处演示改动。改密及账号停用后的令牌失效已包含在 `readers` 套件。

## 答辩流程

1. 读者 `student` 登录，检索《计算机网络》并提交预约。在预约记录查看队首位置。
2. 管理员为该读者借出一册，验证预约已完成和在架数量减少。再次借出同一本实体馆藏会失败。
3. 切回 `student`，按未归还状态筛选并续借，检查应还日期及续借次数。
4. 管理员归还图书，在审计日志展开借出、续借和归还的快照，并查看流通统计。
5. 展示生成列、外键、唯一约束、应用事务，以及 `EXPLAIN ANALYZE` 的百万级书目索引对比。
