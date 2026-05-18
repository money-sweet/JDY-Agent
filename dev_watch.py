"""
开发模式自动重启器
监控文件变更，自动重启 Flask 服务（Windows 稳定版）
用法: python dev_watch.py
"""
import sys
import os
import time
import subprocess
from watchdog.observers import Observer
from watchdog.events import FileSystemEventHandler

# 要监控的文件后缀
WATCH_PATTERNS = ['.py', '.html', '.css', '.js']
# 忽略的目录
IGNORE_DIRS = {'__pycache__', '.git', 'uploads', '.idea', '.venv', 'venv'}


class RestartHandler(FileSystemEventHandler):
    def __init__(self, restart_func):
        self.restart = restart_func
        self.last_restart = 0

    def on_modified(self, event):
        if event.is_directory:
            return
        if any(event.src_path.endswith(p) for p in WATCH_PATTERNS):
            # 防抖：1 秒内多次变更只重启一次
            now = time.time()
            if now - self.last_restart < 1:
                return
            self.last_restart = now
            print(f"\n[变动] {event.src_path}")
            self.restart()


class Runner:
    def __init__(self):
        self.process = None
        self.observer = None

    def start(self):
        print("=" * 50)
        print("JDY Agent 开发模式（自动重启）")
        print("=" * 50)
        print("监控: .py .html .css .js")
        print("访问: http://127.0.0.1:5000")
        print("按 Ctrl+C 停止\n")
        self._run()
        self._watch()

    def _run(self):
        # 先清端口
        self._kill_port(5000)
        if self.process:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except:
                self.process.kill()
        env = os.environ.copy()
        env['PYTHONUNBUFFERED'] = '1'
        self.process = subprocess.Popen(
            [sys.executable, 'app.py'],
            env=env,
            cwd=os.path.dirname(os.path.abspath(__file__))
        )
        print(f"[启动] Flask PID: {self.process.pid}")

    def _kill_port(self, port):
        try:
            result = subprocess.run(
                f'for /f "tokens=5" %a in (\'netstat -ano ^| findstr :{port}\') do taskkill /F /PID %a',
                shell=True, capture_output=True
            )
        except Exception:
            pass

    def _watch(self):
        handler = RestartHandler(self._run)
        self.observer = Observer()
        self.observer.schedule(handler, path='.', recursive=True)
        self.observer.start()
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            self.observer.stop()
            if self.process:
                self.process.terminate()
        self.observer.join()


if __name__ == '__main__':
    try:
        from watchdog.observers import Observer
    except ImportError:
        print("[提示] 正在安装 watchdog...")
        subprocess.check_call([sys.executable, '-m', 'pip', 'install', 'watchdog'])
        from watchdog.observers import Observer

    Runner().start()
