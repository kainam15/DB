"""MySQL client and process helpers for a project-owned instance."""

import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import time

import pymysql


def executable(name):
    extension = ".exe" if os.name == "nt" else ""
    configured = os.environ.get("MYSQL_BIN")
    if configured:
        path = Path(configured) / (name + extension)
    elif found := shutil.which(name):
        path = Path(found)
    elif os.name == "nt":
        path = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "MySQL/MySQL Server 8.0/bin" / (name + extension)
    else:
        raise RuntimeError(f"MySQL 8.0 {name} was not found. Set MYSQL_BIN.")
    if not path.is_file():
        raise RuntimeError(f"MySQL 8.0 {name} was not found at {path}. Set MYSQL_BIN.")
    return str(path)


def connect(port, password, user="root", database=None, *, autocommit=True):
    return pymysql.connect(host="127.0.0.1", port=port, user=user, password=password,
                           database=database, charset="utf8mb4", connect_timeout=3,
                           autocommit=autocommit)


def client_options(port):
    return ["--no-defaults", "--protocol=TCP", "--host=127.0.0.1",
            f"--port={port}", "--user=root", "--default-character-set=utf8mb4"]


def import_sql(port, password, path):
    with path.open("rb") as source:
        subprocess.run([executable("mysql"), *client_options(port), "--binary-mode"],
                       stdin=source, env=dict(os.environ, MYSQL_PWD=password), check=True)


def free_port(port=0):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", port))
        return sock.getsockname()[1]


def server_command(data):
    server = executable("mysqld")
    version = subprocess.run([server, "--no-defaults", "--version"], text=True,
                             capture_output=True, check=True).stdout
    release = re.search(r"\bVer 8\.0\.(\d+)\b", version)
    if not release or int(release[1]) < 26:
        raise RuntimeError(f"MySQL 8.0.26 or newer in the 8.0 series is required before opening {data}.")
    return [server, "--no-defaults", f"--basedir={Path(server).resolve().parents[1]}", f"--datadir={data}"]


def init_server(data, output):
    console = ["--console"] if os.name == "nt" else []
    subprocess.run([*server_command(data), "--initialize-insecure", *console],
                   stdout=output, stderr=subprocess.STDOUT, check=True)


def start_server(data, port, output, *, binlog=True):
    log_options = ["--log-bin=library-bin", "--binlog-format=ROW", "--server-id=1"] if binlog else ["--skip-log-bin"]
    console = ["--console"] if os.name == "nt" else []
    group = subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0
    return subprocess.Popen([*server_command(data), f"--port={port}", "--bind-address=127.0.0.1",
                             "--mysqlx=OFF", "--performance-schema=ON", *log_options, *console],
                            stdout=output, stderr=subprocess.STDOUT, creationflags=group)


def check_instance(cur, data):
    cur.execute("SELECT VERSION(),@@datadir")
    version, datadir = cur.fetchone()
    if Path(datadir).resolve() != data.resolve():
        raise RuntimeError(f"Port belongs to another MySQL instance ({datadir}).")
    if not version.startswith("8.0."):
        raise RuntimeError("This project requires MySQL 8.0.")


def wait_for_db(process, port, password, data):
    for _ in range(90):
        if process.poll() is not None:
            raise RuntimeError("MySQL exited. Inspect the instance log.")
        try:
            with connect(port, password) as conn, conn.cursor() as cur:
                check_instance(cur, data)
                return
        except pymysql.MySQLError:
            time.sleep(1)
    raise RuntimeError("MySQL did not become ready. Inspect the instance log.")


def stop_server(process, port, password, data):
    if process is None or process.poll() is not None:
        return
    try:
        with connect(port, password) as conn, conn.cursor() as cur:
            check_instance(cur, data)
            cur.execute("SHUTDOWN")
    except pymysql.MySQLError:
        # This may be the unrelated server that won a race for this port.
        # Never terminate a process discovered by port.
        if process.poll() is None:
            raise
    process.wait(timeout=30)
