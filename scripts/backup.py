"""Back up the project schema, archive binlogs, and verify isolated recovery."""

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

from scripts.disposable_db import ROOT, isolated
from scripts.mysql_local import check_instance, client_options, connect, executable


COORDINATE = re.compile(rb"(?:SOURCE|MASTER)_LOG_FILE='([^']+)',\s*(?:SOURCE|MASTER)_LOG_POS=(\d+)")
LOG_NAME = re.compile(r"[A-Za-z0-9_-]+\.[0-9]+")


def file_hash(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def stamp():
    return datetime.now().strftime("%Y%m%d-%H%M%S-%f")


def snapshot(port, password, directory):
    with connect(port, password) as conn, conn.cursor() as cur:
        cur.execute("SELECT @@server_uuid")
        server_uuid = cur.fetchone()[0]
    directory.mkdir(parents=True)
    dump = directory / "library.sql"
    subprocess.run([executable("mysqldump"), *client_options(port), "--single-transaction", "--source-data=2",
                    "--set-gtid-purged=OFF", "--no-tablespaces", "--hex-blob", "--routines", "--events",
                    "--triggers", f"--result-file={dump}", "--databases", "library"],
                   env=dict(os.environ, MYSQL_PWD=password), check=True)
    with dump.open("rb") as source:
        coordinate = next((match for line in source if (match := COORDINATE.search(line))), None)
    if coordinate is None:
        raise RuntimeError("Dump has no binlog coordinates. Verify that the source has binlog enabled.")
    manifest = {"schema": "library", "server_uuid": server_uuid, "sha256": file_hash(dump), "file": coordinate[1].decode("ascii"),
                "position": int(coordinate[2])}
    (directory / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return manifest


def read_manifest(directory):
    data = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    if data["schema"] != "library" or not LOG_NAME.fullmatch(data["file"]) or data["position"] < 4:
        raise RuntimeError("Invalid backup manifest.")
    if file_hash(directory / "library.sql") != data["sha256"]:
        raise RuntimeError("Backup checksum mismatch.")
    return data


def coordinate(conn):
    with conn.cursor() as cur:
        cur.execute("SHOW MASTER STATUS")
        result = cur.fetchone()
    if result is None:
        raise RuntimeError("Binary logging is disabled.")
    return result[0], result[1]


def archive(conn, directory):
    manifest = read_manifest(directory)
    target = directory / "binlog"
    target.mkdir(exist_ok=True)
    with conn.cursor() as cur:
        cur.execute("SELECT @@server_uuid,@@log_bin_basename")
        server_uuid, basename = cur.fetchone()
        if server_uuid != manifest["server_uuid"]:
            raise RuntimeError("The backup belongs to another MySQL instance.")
        origin = Path(basename).parent
        cur.execute("FLUSH BINARY LOGS")
        cur.execute("SHOW BINARY LOGS")
        files = [(row[0], row[1]) for row in cur.fetchall()]
    names = [name for name, _ in files]
    if manifest["file"] not in names:
        raise RuntimeError("The first binlog has expired or belongs to another source.")
    archived = {}
    for name, size in files[names.index(manifest["file"]):-1]:
        if not LOG_NAME.fullmatch(name):
            raise RuntimeError(f"Unexpected binlog name {name!r}.")
        destination = target / name
        if destination.exists() and file_hash(destination) != file_hash(origin / name):
            raise RuntimeError(f"Archived binlog differs from source: {name}.")
        if not destination.exists():
            temporary = destination.with_suffix(destination.suffix + ".part")
            with (origin / name).open("rb") as source, temporary.open("wb") as output:
                shutil.copyfileobj(source, output)
            if temporary.stat().st_size != size:
                raise RuntimeError(f"Size mismatch when copying {name}.")
            temporary.rename(destination)
        archived[name] = file_hash(destination)
    (target / "checksums.json").write_text(json.dumps(archived, indent=2) + "\n", encoding="utf-8")
    return list(archived)


def replay(instance, directory, manifest, stop_file, stop_position):
    first, start_position = manifest["file"], manifest["position"]
    if stop_position < 4 or not LOG_NAME.fullmatch(stop_file) or (stop_file == first and stop_position < start_position):
        raise RuntimeError("Invalid recovery coordinate.")
    if (stop_file, stop_position) == (first, start_position):
        return
    binlog = directory / "binlog"
    checksums = json.loads((binlog / "checksums.json").read_text(encoding="utf-8"))
    prefix, start_suffix = first.rsplit(".", 1)
    stop_prefix, stop_suffix = stop_file.rsplit(".", 1)
    if stop_prefix != prefix or len(stop_suffix) != len(start_suffix) or int(stop_suffix) < int(start_suffix):
        raise RuntimeError("Recovery logs do not form one continuous series.")
    paths = []
    for number in range(int(start_suffix), int(stop_suffix) + 1):
        name = f"{prefix}.{number:0{len(start_suffix)}d}"
        path = binlog / name
        if name not in checksums or file_hash(path) != checksums[name]:
            raise RuntimeError(f"Missing or corrupt binlog {name}.")
        paths.append(path)
    if stop_position > paths[-1].stat().st_size:
        raise RuntimeError("Recovery position exceeds the final binlog length.")
    sql = instance.data.parent / "replay.sql"
    with sql.open("wb") as output:
        subprocess.run([executable("mysqlbinlog"), "--no-defaults", "--verify-binlog-checksum", "--database=library",
                        f"--start-position={start_position}", f"--stop-position={stop_position}", *map(str, paths)],
                       stdout=output, check=True)
    instance.load(sql)


def restore(instance, directory, stop=None):
    manifest = read_manifest(directory)
    with instance.root(None) as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM information_schema.SCHEMATA WHERE SCHEMA_NAME='library'")
        if cur.fetchone()[0]:
            raise RuntimeError("The restore destination must have an empty library schema namespace.")
    instance.load(directory / "library.sql")
    if stop is not None:
        replay(instance, directory, manifest, *stop)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    default_port = int(os.getenv("LIBRARY_DB_PORT", "3308"))
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--output", type=Path, default=ROOT / ".local/backups" / stamp())
    create.add_argument("--db-port", type=int, default=default_port)
    logs = sub.add_parser("archive")
    logs.add_argument("backup", type=Path)
    logs.add_argument("--db-port", type=int, default=default_port)
    verify = sub.add_parser("verify")
    verify.add_argument("backup", type=Path)
    verify.add_argument("--stop-file")
    verify.add_argument("--stop-position", type=int)
    args = parser.parse_args()
    if args.command == "verify":
        if (args.stop_file is None) != (args.stop_position is None):
            parser.error("provide both recovery coordinates")
        stop = None if args.stop_file is None else (args.stop_file, args.stop_position)
        with isolated(binlog=False) as instance:
            restore(instance, args.backup, stop)
            with instance.root() as conn, conn.cursor() as cur:
                cur.execute("SELECT COUNT(*) FROM books")
                books = cur.fetchone()[0]
                cur.execute("SELECT COUNT(*) FROM v_current_loans")
                active = cur.fetchone()[0]
                print(f"PASS: isolated recovery, {books} books and {active} active loans")
        return

    password = (ROOT / ".local/mysql-root-password").read_text(encoding="ascii").strip()
    with connect(args.db_port, password, database="library") as conn, conn.cursor() as cur:
        check_instance(cur, ROOT / ".local/mysql")
        if args.command == "create":
            data = snapshot(args.db_port, password, args.output)
            print(f"Backup {args.output} at {data['file']}:{data['position']}")
        else:
            print("Archived:", ", ".join(archive(conn, args.backup)))


if __name__ == "__main__":
    main()
