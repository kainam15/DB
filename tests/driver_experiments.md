# 独立数据库访问实验

## 自动验证

安装与 Python 位数匹配的 MySQL Connector/ODBC Unicode 驱动、JDK 17 或以上及 MySQL Connector/J。设置 `MYSQL_JDBC_JAR` 为 Connector/J 的 jar 路径。可用 `MYSQL_ODBC_DRIVER` 指定 Windows ODBC 管理器中注册的驱动名。 [MySQL Connector/ODBC Windows 安装说明](https://dev.mysql.com/doc/connector-odbc/en/connector-odbc-installation-binary-windows.html)

```powershell
.venv\Scripts\python.exe -m pip install -r tests/requirements.txt
$env:MYSQL_JDBC_JAR = 'D:\drivers\mysql-connector-j-8.4.0.jar'
.venv\Scripts\python.exe tests/driver_checks.py
```

`--only odbc` 或 `--only jdbc` 可单独验证。脚本创建独立 MySQL 8.0 实例和实验账号，查阅中文书目，并在 InnoDB 临时表验证 CRUD、提交及回滚。成功输出 `CRUD and rollback PASS`。GitHub Actions 配置固定的 ODBC 和 JDBC 版本执行两项实验。

## 已启动的项目数据库

实验只读实际 `books`，写操作使用当前连接的临时表，关闭连接自动删除临时数据。通过环境变量 `DB_PASSWORD` 传入实验账号密码。`DB_HOST`、`DB_PORT`、`DB_NAME`、`DB_USER` 默认分别为 `127.0.0.1`、`3308`、`library`、`library`。

```powershell
.venv\Scripts\python.exe tests/exp71_odbc.py
New-Item -ItemType Directory -Force .local/jdbc | Out-Null
javac -encoding UTF-8 -d .local/jdbc tests/LibraryJdbc.java
java -Dfile.encoding=UTF-8 -cp ".local/jdbc;$env:MYSQL_JDBC_JAR" LibraryJdbc
```
