"""Supervise the Windows development API without broadcasting console signals."""

import subprocess
import sys
from threading import Thread


def source_times(directory):
    sources = {}
    for path in directory.rglob("*.py"):
        try:
            sources[path] = path.stat().st_mtime_ns
        except FileNotFoundError:
            # 编辑器可能在扫描期间通过临时文件替换源码。
            continue
    return sources


class LocalApi:
    def __init__(self, root, port, env, log):
        self.root = root
        self.env = env
        self.log = log
        self.command = [sys.executable, "-m", "scripts.local_api", str(port)]
        self.sources = source_times(root / "backend")
        self.process = self._start()

    def _start(self):
        return subprocess.Popen(self.command, cwd=self.root, env=self.env, stdin=subprocess.PIPE,
                                stdout=self.log, stderr=subprocess.STDOUT,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)

    def refresh(self):
        sources = source_times(self.root / "backend")
        if sources != self.sources:
            self.sources = sources
            self.close()
            self.process = self._start()

    def close(self):
        # 利用专用管道的 EOF 通知工作进程退出。Windows 控制台信号可能传给其他进程。
        self.process.stdin.close()
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait(timeout=5)


def serve(port):
    import uvicorn

    server = uvicorn.Server(uvicorn.Config("backend.app:app", host="127.0.0.1", port=port,
                                           timeout_graceful_shutdown=5))

    def wait_for_shutdown():
        sys.stdin.buffer.read()
        server.should_exit = True

    Thread(target=wait_for_shutdown, daemon=True).start()
    server.run()


if __name__ == "__main__":
    serve(int(sys.argv[1]))
