# 图书检索性能报告

2026-12-05 在 Windows 原生 MySQL 8.0.46 上执行，InnoDB 缓冲池 128 MiB，ngram 分词大小 2。每个规模使用独立 schema 和同样的数据生成规则，并从预热后的 9 次请求中取中位数及 P95。

```powershell
.venv\Scripts\python.exe -u -m scripts.benchmark --rows 1000 10000 100000 1000000 --samples 9
```

Benchmark 使用随机回环端口和新数据目录，生成带确定性书名、作者、ISBN 的合成书目。两种 B-tree 方案使用同一书名前缀和作者联合谓词，其余方案与项目的候选书目查询共用 SQL。测试取前 20 个匹配 ID，查询形状覆盖索引筛选，业务列表的外键连接和库存聚合通过 API 集成测试验证。

## 耗时对比

单位为毫秒，每格为中位数。

|    书目数 |     包含 |  前缀 | ngram 全文 | ISBN 包含 | ISBN 精确 | 普通索引 | 联合索引 |
|----------:|---------:|------:|-----------:|----------:|----------:|---------:|---------:|
|     1,000 |    2.519 | 1.017 |      1.222 |     2.742 |     0.632 |    1.132 |    0.805 |
|    10,000 |   15.836 | 1.176 |      0.899 |    14.831 |     0.479 |    1.253 |    0.825 |
|   100,000 |  106.428 | 0.910 |      0.824 |   113.978 |     0.522 |    7.534 |    2.228 |
| 1,000,000 | 1501.923 | 1.116 |      1.119 |  1534.564 |     0.513 |  141.887 |   21.889 |

| 百万条书目 |  检查行数 | P95 毫秒 | `EXPLAIN ANALYZE` 的访问方式                |
|------------|----------:|---------:|---------------------------------------------|
| 包含       | 1,000,000 | 1582.106 | 主键索引顺序扫描后过滤                      |
| 前缀       |         4 |    1.431 | 三个覆盖范围扫描，合并去重                  |
| ngram 全文 |         4 |    1.257 | `ft_books_title_author` 全文查询            |
| ISBN 包含  | 1,000,000 | 1611.914 | 主键索引顺序扫描后过滤                      |
| ISBN 精确  |         1 |    0.599 | `isbn` 唯一键点查                           |
| 普通索引   |    20,020 | 2100.912 | `idx_title` 范围扫描，访问完整记录核对作者  |
| 联合索引   |    20,020 |   24.405 | `(title,author)` 范围扫描，可从索引读取作者 |

百万级导入耗时 33.59 秒，新增联合索引耗时 6.86 秒，新增全文索引耗时 199.26 秒。两种联合谓词测试的检查行数相同，观察到的差异与覆盖索引减少记录读取一致。单批测量中的普通索引 P95 包含一次较慢的访问，延迟会随缓存和数据分布变化。

## 项目采用的查询方式

- 保留任意位置包含查询，提供书名、作者、ISBN 前缀查询及 ISBN 精确查询。前缀查询用已有 B-tree 索引，前端可选择检索方式。分页后再汇总候选书目的馆藏。
- `004_search.sql` 添加书名和作者的 ngram 全文索引，支持中文文本。全文语义由分词与停用词决定，查询短词或需要逐字包含时可选择包含方式。参考 [MySQL ngram 全文解析器](https://dev.mysql.com/doc/refman/8.0/en/fulltext-search-ngram.html)。
- 联合索引用于实验中的双字段谓词，应用查询按单字段分支检索。普通索引和联合索引的两组结果在各规模核对过命中 ID。

每次运行输出 `logs/benchmark/<批次>/benchmark.md` 和 `benchmark.json`。JSON 包含完整 `EXPLAIN ANALYZE`、`performance_schema` 的会话级 `ROWS_EXAMINED`、服务器耗时及返回 ID。实验借鉴 sysbench 对数据准备、预热、测量的安排。 [sysbench OLTP 源码](https://github.com/akopytov/sysbench/blob/master/src/lua/oltp_common.lua)、[MySQL EXPLAIN ANALYZE](https://dev.mysql.com/doc/refman/8.0/en/explain.html#explain-analyze)、[Performance Schema 语句历史表](https://dev.mysql.com/doc/refman/8.0/en/performance-schema-events-statements-history-table.html)

## 标签页切换与列表性能

2026-12-05 在同一台 Windows 机器上，以 Chrome 158（无头，1366 × 900）、MySQL 8.0.46 和 Vite 生产构建对比 `10a13e0` 与优化版。每个规模的书目、馆藏、账号、借阅和预约分别为 100、1,000、10,000 条，分类固定 20 条，审计由触发器生成。预热九个管理员页面后，在办理借还、借阅记录、预约记录、图书检索、读者账号之间连续切换两轮，每轮 100 次。

### Chrome Performance 和 Network

P95 从触发导航按钮到第二个动画帧。主线程耗时取 Chrome 的 `TaskDuration`，覆盖第一轮切换及随后请求排空的阶段。待完成请求数包含 Chrome 已排队的 GET。表中每格为旧版 → 优化版。

| 数据规模 | 切换 P95（ms） | 主线程耗时（ms） | 100 次切换的 GET | 未完成 GET 峰值 |
|---------:|---------------:|-----------------:|-----------------:|----------------:|
|      100 |    13.3 → 16.5 |    936.8 → 818.8 |          180 → 0 |          77 → 0 |
|    1,000 |    14.2 → 16.5 |  1,175.9 → 816.9 |          180 → 0 |         147 → 0 |
|   10,000 |    14.5 → 16.4 |  4,985.6 → 822.4 |          180 → 0 |         174 → 0 |

万级数据下，旧版最后一次切换之后还需约 58.7 秒排空请求。优化版在切换期间始终没有待完成 GET。Chrome 记录的渲染主线程 50 ms 及以上任务从 5 个降到 0 个，最大切换耗时从 133.0 ms 降到 17.0 ms。首次访问全部管理员页面时，GET 从 15 个降到 10 个，Chrome 记录的传输量从 5,111,979 B 降到 38,872 B。

万级数据下，优化版预热及两轮结束后，强制 GC 查得的 DOM 节点均为 4,212 个，监听器均为 359 个，JavaScript 堆分别为 3.75、3.88、3.93 MiB。旧版万级页面在第一轮结束后有 130,107 个 DOM 节点，堆为 26.29 MiB。百条数据时，`KeepAlive` 保留多个已访问页面，DOM 节点从旧版的 1,407 个增至 3,937 个。

退出回归中，先将指针移到登录页标题，释放浏览器测试框架对旧按钮的引用，再执行 GC。该轮退出前的 DOM 节点数为 2,515，退出后为 50。 [Playwright Issue #41462](https://github.com/microsoft/playwright/issues/41462)

### 分页、执行计划和连接池

书目、借阅和审计已有 SQL 分页。馆藏、读者、预约和分类新增 `page`、`size`，传入 `page` 返回分页对象，省略时沿用原有数组。流通统计仍返回汇总和前十名。馆藏及读者选择器打开时才查询，每页最多 20 项，使用 `include_total=false` 多查一条判断是否还有下一页。图书编辑所需的分类字典在会话中共享。

| 万级数据探测请求   |  旧版响应体 | 优化版响应体 | 优化版 SELECT 次数（含鉴权） |
|--------------------|------------:|-------------:|-----------------------------:|
| 读者列表首页       |   788,803 B |      1,559 B |                            3 |
| 在架馆藏选择器首页 | 2,023,503 B |      3,768 B |                            2 |
| 等待中的预约首页   |   681,041 B |      4,144 B |                            3 |

- 按书目找馆藏使用 `book_copies.book_id`，在借占位使用 `loans.uq_active_copy`。在架选择器首页的 `LIMIT 21` 在样本中读取约 22 条候选记录。馆藏编号或书名的任意位置包含查询在命中稀少时仍可能扫描整个馆藏，样本中搜索 `B001` 的单次 HTTP 请求约 92 ms。
- 预约先按权限、状态和 ID 取当前页，再连接书目、读者并计算顺位。`EXPLAIN ANALYZE` 中顺位计算只执行 20 次，使用 `idx_reservation_queue` 查同书目的等待记录。采样接口各执行固定的 2 到 5 条 SELECT，包含鉴权查询。
- 万级 Chrome 流程中，SQLAlchemy 连接池的签出峰值从 6 降至 2，额外连接从 1 降至 0。本地单进程沿用默认池大小 5、最多额外 10 条连接及 `pool_pre_ping`。 [SQLAlchemy 连接池](https://docs.sqlalchemy.org/en/20/core/pooling.html)

### 缓存规则与回归

书目、馆藏、借阅、预约和审计缓存 15 秒，统计 30 秒，读者 60 秒，规则 2 分钟，分类 5 分钟。每个会话至多保留 160 个 GET 结果。同一 URL 的并发调用共享请求，页面离开或新筛选生效后释放旧请求，分类和规则的共享读取可以完成并供其他页面使用。写操作成功时立即使受影响的查询及旧响应失效，退出清除会话缓存和页面实例。其他会话的写入在相应缓存到期后的再次访问或主动查询时可见，借出、归还、续借仍由数据库事务校验。

缓存有效期和写入失效关系由 [api.js](../frontend/src/api.js) 维护，页面刷新和分页由 [useGet.js](../frontend/src/useGet.js) 管理。

标签组件的激活和清理使用 Vue `KeepAlive`。GET 请求复用、最后一位调用者离开时的取消以及拦截失效响应，参考 TanStack Query 的实现和讨论。分页沿用现有 API 约定，参考 fastapi-pagination 将计数和切片分别执行的做法。 [Vue KeepAlive 源码](https://github.com/vuejs/core/blob/main/packages/runtime-core/src/components/KeepAlive.ts)、[Vue PR #15981](https://github.com/vuejs/core/pull/15981)、[TanStack Query 并发去重](https://github.com/TanStack/query/discussions/608)、[取消语义 Issue #3492](https://github.com/TanStack/query/issues/3492)、[失效响应 PR #12481](https://github.com/TanStack/query/pull/12481)、[fastapi-pagination 源码](https://github.com/uriyyo/fastapi-pagination/blob/main/fastapi_pagination/ext/sqlalchemy.py)

### 复现

使用已安装的 Chrome。在仓库根目录运行，脚本会启动隔离的 MySQL 和 API。添加 `--verify` 后，测量结束再进行搜索取消、状态保留、跨页缓存失效、借还及角色切换的浏览器回归。

```powershell
npm.cmd install --prefix .local/tab-benchmark --no-save --no-package-lock playwright@1.58.2
npm.cmd --prefix frontend run build
node --test frontend/tests/api.test.js
.venv\Scripts\python.exe -u tests/tab_performance.py --verify
.venv\Scripts\python.exe -u tests/run.py
```

旧版对比使用 `--source` 指向基线代码目录，`--dist` 指向该版本的前端生产构建。产物在 `logs/benchmark/tabs-<批次>/`。Chrome Performance 可导入 `chrome-<行数>.json`，其余 JSON 包含每次切换的耗时、Network 请求记录、内存计数和各 API 的 `EXPLAIN ANALYZE`。
