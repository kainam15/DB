# 独立数据库访问实验
先运行项目 start.cmd，使 MySQL 监听 3308。使用演示账号，通过环境变量 DB_PASSWORD 提供密码（DB_USER 默认 library）。

7.1：安装与 Python 位数匹配的 MySQL Connector/ODBC Unicode 驱动，另建实验虚拟环境并安装 pyodbc。运行 python tests/exp71_odbc.py。可用 MYSQL_ODBC_DRIVER 指定注册驱动名称。
7.2：安装 JDK 17 或以上及 MySQL Connector/J，将 jar 路径放入 classpath。在项目根目录执行 javac -encoding UTF-8 tests/LibraryJdbc.java，再执行 java -cp "tests;C:\\path\\mysql-connector-j.jar" LibraryJdbc。
两者均只读查询 books；写操作仅使用独立连接的 InnoDB 临时表，关闭连接自动清理，不改动业务表。成功输出 CRUD and rollback PASS。
