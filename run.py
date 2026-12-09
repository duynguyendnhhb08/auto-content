from __future__ import annotations

import argparse
import os
import socket
import sys
import threading
import time
import webbrowser

import certifi
import uvicorn

# Ensure HTTPS requests work reliably in frozen executables on any machine
os.environ.setdefault("SSL_CERT_FILE", certifi.where())
os.environ.setdefault("REQUESTS_CA_BUNDLE", certifi.where())

# Import app directly so PyInstaller bundles the entire ASGI app cleanly
from app.main import app  # noqa: E402


def find_available_port(host: str, preferred_port: int, max_tries: int = 20) -> int:
    for p in range(preferred_port, preferred_port + max_tries):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, p))
                return p
            except OSError:
                continue
    return preferred_port


def open_browser_later(url: str) -> None:
    time.sleep(1.3)
    webbrowser.open(url)


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    parser = argparse.ArgumentParser(description="X-JP Radar Dashboard")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8088)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    port = find_available_port(args.host, args.port)
    url = f"http://{args.host}:{port}"

    print("=" * 60)
    print("  X-JP RADAR — Quet Tin Soc & Trend X Nhat Ban")
    print(f"  Dashboard: {url}")
    print("  (Giu cua so nay mo khi su dung. Dong cua so de tat tool.)")
    print("=" * 60)

    if not args.no_browser:
        threading.Thread(target=open_browser_later, args=(url,), daemon=True).start()

    uvicorn.run(app, host=args.host, port=port, log_level="info")


if __name__ == "__main__":
    main()
