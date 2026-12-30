"""Start one loopback-only instance and open the default browser when ready."""
import json
from pathlib import Path
import sys
import threading
import time
import webbrowser
from urllib.request import ProxyHandler, build_opener

URL = "http://127.0.0.1:8765/"
STOP = Path(__file__).resolve().parents[1] / ".work" / "stop-zhiwei"
local = build_opener(ProxyHandler({}))


def ready():
    try:
        with local.open(URL + "api/status", timeout=1) as response:
            return json.load(response).get("service") == "zhiwei"
    except (OSError, ValueError, AttributeError):
        return False


def open_when_ready():
    for _ in range(80):
        if ready():
            webbrowser.open(URL)
            return
        time.sleep(0.25)


def watch_stop(server):
    while not server.should_exit:
        if STOP.exists():
            STOP.unlink(missing_ok=True)
            server.should_exit = True
            return
        time.sleep(0.5)


def main():
    print("知微 · 文本检测平台   " + URL, flush=True)
    if "--stop" in sys.argv:
        if ready():
            STOP.touch()
            print("正在停止本地检测服务，等待当前任务结束。")
        return
    if ready():
        if "--no-browser" not in sys.argv:
            webbrowser.open(URL)
        return
    import uvicorn
    from workbench import DIST, app, PORTABLE, TASKS, enabled

    if PORTABLE:
        if not all(enabled(name) for name in TASKS.values()):
            raise SystemExit("缺少轻量模型文件。请完整解压发行包，保留 portable 文件夹。")
        print("轻量版 · 使用内置 SVM 双模型，首次运行无需下载权重。", flush=True)

    if not (DIST / "index.html").is_file():
        raise SystemExit("请先构建网页。运行 npm.cmd --prefix web run build")
    print("使用期间请保留此窗口。按 Ctrl+C 停止服务。", flush=True)
    STOP.parent.mkdir(exist_ok=True)
    STOP.unlink(missing_ok=True)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8765, access_log=False))
    threading.Thread(target=watch_stop, args=(server,), daemon=True).start()
    if "--no-browser" not in sys.argv:
        threading.Thread(target=open_when_ready, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
