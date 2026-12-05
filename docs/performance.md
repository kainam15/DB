# 图书检索性能报告

2026-12-05 在 Windows 原生 MySQL 8.0.46 上执行，InnoDB 缓冲池 128 MiB，ngram 分词大小 2。每个规模使用独立 schema 和同样的数据生成规则，并从预热后的 9 次请求中取中位数及 P95。

```powershell
.venv\Scripts\python.exe -u -m scripts.benchmark --rows 1000 10000 100000 1000000 --samples 9
```

Benchmark 使用随机回环端口和新数据目录，生成带确定性书名、作者、ISBN 的合成书目。两种 B-tree 方案使用同一书名前缀和作者联合谓词，其余方案与项目的候选书目查询共用 SQL。测试取前 20 个匹配 ID，查询形状覆盖索引筛选，业务列表的外键连接和库存聚合通过 API 集成测试验证。

## 耗时对比

单位为毫秒，每格为中位数。

| 书目数 | 包含 | 前缀 | ngram 全文 | ISBN 包含 | ISBN 精确 | 普通索引 | 联合索引 |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 2.519 | 1.017 | 1.222 | 2.742 | 0.632 | 1.132 | 0.805 |
| 10,000 | 15.836 | 1.176 | 0.899 | 14.831 | 0.479 | 1.253 | 0.825 |
| 100,000 | 106.428 | 0.910 | 0.824 | 113.978 | 0.522 | 7.534 | 2.228 |
| 1,000,000 | 1501.923 | 1.116 | 1.119 | 1534.564 | 0.513 | 141.887 | 21.889 |

| 百万条书目 | 检查行数 | P95 毫秒 | `EXPLAIN ANALYZE` 的访问方式 |
| --- | ---: | ---: | --- |
| 包含 | 1,000,000 | 1582.106 | 主键索引顺序扫描后过滤 |
| 前缀 | 4 | 1.431 | 三个覆盖范围扫描，合并去重 |
| ngram 全文 | 4 | 1.257 | `ft_books_title_author` 全文查询 |
| ISBN 包含 | 1,000,000 | 1611.914 | 主键索引顺序扫描后过滤 |
| ISBN 精确 | 1 | 0.599 | `isbn` 唯一键点查 |
| 普通索引 | 20,020 | 2100.912 | `idx_title` 范围扫描，访问完整记录核对作者 |
| 联合索引 | 20,020 | 24.405 | `(title,author)` 范围扫描，可从索引读取作者 |

百万级导入耗时 33.59 秒，新增联合索引耗时 6.86 秒，新增全文索引耗时 199.26 秒。两种联合谓词测试的检查行数相同，观察到的差异与覆盖索引减少记录读取一致。单批测量中的普通索引 P95 包含一次较慢的访问，延迟会随缓存和数据分布变化。

## 项目采用的查询方式

- 保留任意位置包含查询，提供书名、作者、ISBN 前缀查询及 ISBN 精确查询。前缀查询用已有 B-tree 索引，前端可选择检索方式。分页后再汇总候选书目的馆藏。
- `004_search.sql` 添加书名和作者的 ngram 全文索引，支持中文文本。全文语义由分词与停用词决定，查询短词或需要逐字包含时可选择包含方式。参考 [MySQL ngram 全文解析器](https://dev.mysql.com/doc/refman/8.0/en/fulltext-search-ngram.html)。
- 联合索引用于实验中的双字段谓词，应用查询按单字段分支检索。普通索引和联合索引的两组结果在各规模核对过命中 ID。

每次运行输出 `logs/benchmark/<批次>/benchmark.md` 和 `benchmark.json`。JSON 包含完整 `EXPLAIN ANALYZE`、`performance_schema` 的会话级 `ROWS_EXAMINED`、服务器耗时及返回 ID。实验借鉴 sysbench 对数据准备、预热、测量的安排。 [sysbench OLTP 源码](https://github.com/akopytov/sysbench/blob/master/src/lua/oltp_common.lua)、[MySQL EXPLAIN ANALYZE](https://dev.mysql.com/doc/refman/8.0/en/explain.html#explain-analyze)、[Performance Schema 语句历史表](https://dev.mysql.com/doc/refman/8.0/en/performance-schema-events-statements-history-table.html)
