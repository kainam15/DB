"""Create a disposable MySQL 8.0 instance on a random loopback port."""

from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
import secrets
from tempfile import TemporaryDirectory


from scripts.migrate import DATABASE, migrate
from scripts.mysql_local import connect, free_port, import_sql, init_server, start_server, stop_server, wait_for_db
from scripts.provision import APP_USER, LAB_USER, provision_roles, seed_demo_accounts


ROOT = Path(__file__).resolve().parents[1]


@dataclass
class Instance:
    data: Path
    port: int
    password: str
    app_password: str
    lab_password: str

    def root(self, database="library", *, autocommit=True):
        return connect(self.port, self.password, database=database, autocommit=autocommit)

    def app(self):
        return connect(self.port, self.app_password, user=APP_USER, database="library")

    def lab(self):
        return connect(self.port, self.lab_password, user=LAB_USER, database="library")

    def load(self, path):
        import_sql(self.port, self.password, path)

    def initialize(self, *, legacy=False, demo=True):
        self.load(DATABASE / "01-schema.sql")
        if demo:
            self.load(DATABASE / "02-seed.sql")
        else:
            with self.root() as conn, conn.cursor() as cur:
                cur.execute("INSERT INTO borrowing_rules(id,max_books,loan_days) VALUES (1,5,30)")
        if not legacy:
            self.upgrade(demo=demo)

    def upgrade(self, *, demo=True):
        with self.root() as conn:
            migrate(conn)
            provision_roles(conn, self.app_password, self.lab_password)
            if demo:
                seed_demo_accounts(conn)


@contextmanager
def isolated(*, binlog=True):
    area = ROOT / ".local/test-runs"
    area.mkdir(parents=True, exist_ok=True)
    logs = ROOT / "logs/test-runs"
    logs.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="mysql-", dir=area) as directory:
        path = Path(directory)
        with (logs / f"{path.name}.log").open("ab") as log:
            instance = Instance(path / "data", free_port(), "", secrets.token_hex(16), secrets.token_hex(16))
            init_server(instance.data, log)
            process = start_server(instance.data, instance.port, log, binlog=binlog)
            try:
                wait_for_db(process, instance.port, instance.password, instance.data)
                with instance.root(None) as conn, conn.cursor() as cur:
                    password = secrets.token_hex(16)
                    cur.execute("ALTER USER 'root'@'localhost' IDENTIFIED BY %s", (password,))
                    instance.password = password
                yield instance
            finally:
                # Terminate only the child we just created if early setup failed.
                try:
                    stop_server(process, instance.port, instance.password, instance.data)
                except Exception:
                    process.terminate()
                    process.wait(timeout=30)
                    raise
