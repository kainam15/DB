"""Check the ODBC and JDBC experiments against an automatically configured lab role."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.disposable_db import isolated
from scripts.provision import LAB_USER


def java_tool(name):
    if java_home := os.getenv("JAVA_HOME"):
        executable = Path(java_home) / "bin" / (name + (".exe" if os.name == "nt" else ""))
        if executable.is_file():
            return str(executable)
    if executable := shutil.which(name):
        return executable
    raise RuntimeError(f"JDK 17 or newer is required: {name} not found.")


def run(instance, only=None):
    env = dict(os.environ, DB_HOST="127.0.0.1", DB_PORT=str(instance.port), DB_NAME="library",
               DB_USER=LAB_USER, DB_PASSWORD=instance.lab_password, PYTHONUTF8="1")
    if only != "jdbc":
        subprocess.run([sys.executable, str(ROOT / "tests/exp71_odbc.py")], cwd=ROOT, env=env, check=True)
        print("PASS: ODBC Unicode queries, temporary CRUD and rollback", flush=True)
    if only != "odbc":
        jar = Path(os.environ["MYSQL_JDBC_JAR"]).resolve(strict=True)
        with TemporaryDirectory(prefix="jdbc-", dir=instance.data.parent) as classes:
            subprocess.run([java_tool("javac"), "-encoding", "UTF-8", "-d", classes,
                            str(ROOT / "tests/LibraryJdbc.java")], cwd=ROOT, check=True)
            subprocess.run([java_tool("java"), "-Dfile.encoding=UTF-8", "-cp", os.pathsep.join((classes, str(jar))),
                            "LibraryJdbc"], cwd=ROOT, env=env, check=True)
        print("PASS: JDBC Unicode queries, temporary CRUD and rollback", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=("odbc", "jdbc"))
    args = parser.parse_args()
    with isolated() as instance:
        instance.initialize()
        run(instance, args.only)


if __name__ == "__main__":
    main()
