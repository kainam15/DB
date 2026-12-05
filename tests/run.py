"""Run DB and HTTP integration checks in a disposable native MySQL instance."""

import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.error import URLError
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import reload_checks
import smoke
from api_checks import catalog, circulation, readers, reports
from db_checks import access, migrations, objects, recovery, transactions
from scripts.disposable_db import isolated
from scripts.mysql_local import free_port
from scripts.provision import APP_USER


DB_SUITES = {"access": access.privileges, "objects": objects.run, "transactions": transactions.run}
API_SUITES = ("smoke", "catalog", "readers", "circulation", "reports")
SUITES = ("migration", *DB_SUITES, *API_SUITES, "reload")


@contextmanager
def api_server(instance):
    port = free_port()
    base = f"http://127.0.0.1:{port}/api"
    env = dict(os.environ, PYTHONUTF8="1", SESSION_SECRET="integration-tests-only",
               DATABASE_URL=f"mysql+pymysql://{APP_USER}:{instance.app_password}@127.0.0.1:{instance.port}/library?charset=utf8mb4")
    path = ROOT / "logs/test-runs" / f"{instance.data.parent.name}-api.log"
    with path.open("ab") as log:
        process = subprocess.Popen([sys.executable, "-m", "uvicorn", "backend.app:app",
                                    "--host", "127.0.0.1", "--port", str(port)], cwd=ROOT, env=env,
                                   stdout=log, stderr=subprocess.STDOUT)
        try:
            for _ in range(80):
                if process.poll() is not None:
                    raise RuntimeError(f"API exited: {path}")
                try:
                    with urlopen(base + "/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    time.sleep(0.25)
            else:
                raise RuntimeError(f"API health never became ready: {path}")
            yield base
        finally:
            process.terminate()
            process.wait(timeout=15)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", action="append", choices=SUITES,
                        help="Run only this business area; may be repeated. The default runs all suites.")
    parser.add_argument("--recovery", action="store_true", help="Verify full backup and binlog PITR on separate instances")
    parser.add_argument("--drivers", action="store_true", help="Also run the ODBC and JDBC labs using installed drivers")
    args = parser.parse_args()
    selected = set(args.suite or SUITES)
    with isolated() as instance:
        print(f"Isolated test logs: logs/test-runs/{instance.data.parent.name}*", flush=True)
        if "migration" in selected:
            migrations.legacy_upgrade(instance)
        else:
            instance.initialize()
        for name, suite in DB_SUITES.items():
            if name in selected:
                suite(instance)
        if selected.intersection(API_SUITES):
            with api_server(instance) as base:
                smoke.BASE = base
                suites = {
                    "smoke": smoke.main, "catalog": lambda: catalog.run(instance), "readers": readers.run,
                    "circulation": circulation.run, "reports": lambda: reports.run(instance),
                }
                for name, suite in suites.items():
                    if name in selected:
                        suite()
        if "reload" in selected:
            reload_checks.run(instance)
        if args.recovery:
            recovery.recovery(instance)
        if args.drivers:
            from driver_checks import run
            run(instance)
    print("PASS: isolated database and API integration suite")


if __name__ == "__main__":
    main()
