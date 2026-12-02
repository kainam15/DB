# 校园图书借阅管理系统

数据库课程大作业，基于 Vue 3、FastAPI 和 MySQL 8.0。

## 快速启动

安装 Python 3.11、Node.js 和 MySQL 8.0（Windows），在项目根目录执行：

```bat
setup.cmd
start.cmd
```

首次安装运行 `setup.cmd`，以后只需 `start.cmd`；按 Ctrl+C 停止。

- [系统首页](http://localhost:3000)
- [API 接口文档](http://localhost:8000/docs)

## 主要功能

- 管理员与读者登录
- 图书查询、书目与馆藏管理
- 借书、还书、借阅历史及逾期查询
- 借阅规则配置

## 项目文档

- [开发与运行指南](docs/development.md)：演示账号、本地开发、数据库连接、日志管理
- [数据库设计](docs/design.md)：需求、E-R 图、关系模式、功能范围及答辩演示
- [测试与验收](docs/testing.md)：测试命令及注意事项