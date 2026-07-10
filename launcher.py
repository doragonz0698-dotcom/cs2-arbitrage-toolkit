from __future__ import annotations

import os
import sys
import threading
import time
import traceback
import urllib.error
import urllib.request
import webbrowser
from multiprocessing import freeze_support
from pathlib import Path

import uvicorn
from dotenv import load_dotenv


def _runtime_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def _log(message: str) -> None:
    try:
        path = _runtime_dir() / "CS2ArbitrageToolkit.log"
        with path.open("a", encoding="utf-8") as handle:
            handle.write(time.strftime("%Y-%m-%d %H:%M:%S") + " " + message + "\n")
    except Exception:
        pass


def _open_browser(url: str) -> None:
    webbrowser.open(url)


def _load_local_env() -> None:
    runtime = _runtime_dir()
    for env_path in (runtime / ".env", runtime.parent / ".env"):
        if env_path.exists():
            load_dotenv(dotenv_path=env_path, override=False)


def _serve(host: str, port: int) -> None:
    try:
        config = uvicorn.Config(
            "app.main:app",
            host=host,
            port=port,
            reload=False,
            log_config=None,
            access_log=False,
        )
        server = uvicorn.Server(config)
        server.run()
    except Exception:
        _log("server error\n" + traceback.format_exc())


def _is_ready(url: str, timeout_seconds: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=timeout_seconds) as response:
            return response.status < 500
    except (OSError, urllib.error.URLError):
        return False


def _wait_until_ready(url: str, timeout_seconds: float = 90.0) -> None:
    deadline = time.time() + timeout_seconds
    last_error: Exception | None = None
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as response:
                if response.status < 500:
                    return
        except (OSError, urllib.error.URLError) as exc:
            last_error = exc
        time.sleep(0.25)
    raise RuntimeError(f"Local server did not become ready: {last_error}")


def _open_client_window(url: str) -> None:
    try:
        import webview
    except Exception:
        _log("webview import failed; falling back to browser\n" + traceback.format_exc())
        _open_browser(url)
        while True:
            time.sleep(3600)

    try:
        _log("opening webview " + url)
        webview.create_window(
            "CS2 Arbitrage Toolkit",
            url,
            width=1480,
            height=920,
            min_size=(1080, 700),
            text_select=True,
        )
        webview.start(private_mode=False)
    except Exception:
        _log("webview failed; falling back to browser\n" + traceback.format_exc())
        _open_browser(url)
        while True:
            time.sleep(3600)


def main() -> None:
    freeze_support()
    os.chdir(_runtime_dir())
    _load_local_env()
    host = os.getenv("APP_HOST", "127.0.0.1")
    port = int(os.getenv("APP_PORT", "8787"))
    url_host = "localhost" if host in {"0.0.0.0", "127.0.0.1"} else host
    base_url = f"http://{url_host}:{port}"
    health_url = f"{base_url}/health"
    server_thread: threading.Thread | None = None
    if _is_ready(health_url):
        _log("using existing local server " + base_url)
    else:
        _log(f"starting local server {host}:{port}")
        server_thread = threading.Thread(target=_serve, args=(host, port), daemon=True)
        server_thread.start()
        _wait_until_ready(health_url)
        _log("server ready " + base_url)
    if os.getenv("APP_CLIENT_MODE", "webview").strip().lower() == "browser":
        _open_browser(f"{base_url}/ui")
        if server_thread is not None:
            server_thread.join()
        else:
            while True:
                time.sleep(3600)
        return
    _open_client_window(f"{base_url}/ui")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        _log("fatal error\n" + traceback.format_exc())
        raise
