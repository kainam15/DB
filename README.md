# 校园图书借阅管理系统

数据库课程大作业，基于 Vue 3、FastAPI 和 MySQL 8.0。

## 快速启动

安装 Python 3.11、Node.js 和 MySQL 8.0（Windows）。在项目根目录执行下面两条命令。

```bat
setup.cmd
start.cmd
```

首次安装运行 `setup.cmd`，以后只需 `start.cmd`。已有数据库在启动时先备份再迁移，按 Ctrl+C 停止。

- [系统首页](http://localhost:3000)
- [API 接口文档](http://localhost:8000/docs)

## 主要功能

- 管理员与读者登录
- 书名、作者及 ISBN 检索，书目、分类、实体馆藏和读者管理
- 借阅、归还、续借、预约排队和借阅记录查询
- 流通统计、借阅规则配置和数据变更审计

## 项目文档

- [答辩代码地图](docs/code-map.md)按操作定位前端、API、SQL 和测试。
- [数据库对象速查](database/objects/README.md)和[数据库字典](docs/data-dictionary.md)列出当前定义、字段及约束。
- [开发与运行指南](docs/development.md)涵盖本地运行、版本迁移、备份和恢复。
- [数据库设计](docs/design.md)涵盖 E-R 图、关系模式、事务和范式。
- [测试与验收](docs/testing.md)涵盖隔离验收、CI 和答辩流程。
- [性能报告](docs/performance.md)记录千级到百万级书目的执行计划和实测对比。
- [教材实验对应表](docs/experiments.md)给出实验主题、代码和验证入口。
