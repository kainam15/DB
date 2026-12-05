import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import time
from unittest.mock import patch
from urllib.request import urlopen

import smoke
from api_checks import login
from scripts.local import backend_environment
from scripts.local_api import LocalApi
from scripts.mysql_local import free_port


ROOT = Path(__file__).resolve().parents[1]


def wait_for_api(service, url):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        service.refresh()
        if service.process.poll() is not None:
            raise RuntimeError("API worker exited. Inspect the reload test log.")
        try:
            with urlopen(url, timeout=0.5) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.2)
    raise RuntimeError(f"API did not respond at {url}. Inspect the reload test log.")


def run(instance):
    port = free_port()
    base = f"http://127.0.0.1:{port}/api"
    path = ROOT / "logs/test-runs" / f"{instance.data.parent.name}-reload.log"
    with patch.dict(os.environ, {"SESSION_SECRET": ""}):
        env = backend_environment(instance.port, instance.app_password)
    with TemporaryDirectory(prefix="reload-", dir=instance.data.parent) as directory, path.open("ab") as log:
        root = Path(directory)
        shutil.copytree(ROOT / "backend", root / "backend", ignore=shutil.ignore_patterns("__pycache__"))
        # 子进程从隔离目录加载被修改的 API。复用项目启动器的工作进程逻辑。
        env["PYTHONPATH"] = str(ROOT)
        service = LocalApi(root, port, env, log)
        try:
            wait_for_api(service, base + "/health")
            original_pid = service.process.pid
            with patch.object(smoke, "BASE", base):
                token = login("admin")["token"]
                with (root / "backend/app.py").open("a", encoding="utf-8") as source:
                    source.write('\n\n@app.get("/api/reload-check")\ndef reload_check():\n    return {"ready": True}\n')
                wait_for_api(service, base + "/reload-check")
                assert service.process.pid != original_pid
                assert smoke.call("/books?limit=1", token=token)
        finally:
            service.close()
    print("PASS: backend source reload preserves an authenticated session")
