from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path
from typing import Any, Dict, Tuple

import httpx

from app.config import APP_ROOT, DATA_DIR
from app.version import APP_VERSION, GITHUB_RELEASES_API, GITHUB_REPO, PORTABLE_ASSET_NAME

HEADERS = {
    "User-Agent": f"X-JP-Radar/{APP_VERSION}",
    "Accept": "application/vnd.github+json",
}


def parse_semver(ver: str) -> Tuple[int, ...]:
    nums = [int(x) for x in re.findall(r"\d+", ver or "0")]
    while len(nums) < 3:
        nums.append(0)
    return tuple(nums[:3])


def is_newer_version(latest: str, current: str) -> bool:
    return parse_semver(latest) > parse_semver(current)


async def check_for_updates() -> Dict[str, Any]:
    is_frozen = bool(getattr(sys, "frozen", False))
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            resp = await client.get(GITHUB_RELEASES_API, headers=HEADERS)
            if resp.status_code == 404:
                return {
                    "ok": True,
                    "current_version": APP_VERSION,
                    "latest_version": APP_VERSION,
                    "update_available": False,
                    "is_frozen": is_frozen,
                    "repo": GITHUB_REPO,
                    "message": "Chưa có bản Release nào được phát hành trên GitHub.",
                }
            resp.raise_for_status()
            data = resp.json()

        tag = str(data.get("tag_name") or "").strip()
        latest_ver = tag.lstrip("vV") or APP_VERSION
        assets = data.get("assets") or []

        download_url = ""
        asset_name = ""
        asset_size = 0
        for a in assets:
            name = str(a.get("name") or "")
            if name.lower() == PORTABLE_ASSET_NAME.lower() or (
                name.lower().endswith(".zip") and "windows" in name.lower()
            ):
                download_url = str(a.get("browser_download_url") or "")
                asset_name = name
                asset_size = int(a.get("size") or 0)
                break

        update_avail = is_newer_version(latest_ver, APP_VERSION)
        return {
            "ok": True,
            "current_version": APP_VERSION,
            "latest_version": latest_ver,
            "tag_name": tag,
            "release_name": str(data.get("name") or tag),
            "release_notes": str(data.get("body") or "").strip(),
            "release_url": str(data.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases"),
            "published_at": str(data.get("published_at") or ""),
            "download_url": download_url,
            "asset_name": asset_name,
            "asset_size": asset_size,
            "update_available": update_avail,
            "is_frozen": is_frozen,
            "repo": GITHUB_REPO,
            "message": (
                f"Đã có bản mới v{latest_ver}!" if update_avail else f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION})."
            ),
        }
    except Exception as exc:
        return {
            "ok": False,
            "current_version": APP_VERSION,
            "latest_version": APP_VERSION,
            "update_available": False,
            "is_frozen": is_frozen,
            "repo": GITHUB_REPO,
            "error": f"Không kiểm tra được cập nhật từ GitHub: {exc}",
        }


def _exit_soon(delay: float = 1.0) -> None:
    time.sleep(delay)
    os._exit(0)


async def apply_update() -> Dict[str, Any]:
    info = await check_for_updates()
    if not info.get("ok"):
        raise RuntimeError(info.get("error") or "Không kiểm tra được bản cập nhật.")
    if not info.get("update_available"):
        return {
            "status": "up_to_date",
            "message": f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION}).",
        }

    is_frozen = bool(getattr(sys, "frozen", False))

    # --- MODE A: Frozen Windows Portable EXE self-update ---
    if is_frozen:
        dl_url = info.get("download_url")
        if not dl_url:
            raise RuntimeError(
                f"Bản release {info.get('tag_name')} chưa đính kèm file {PORTABLE_ASSET_NAME}."
            )

        tmp_root = DATA_DIR / "_update_tmp"
        if tmp_root.exists():
            shutil.rmtree(tmp_root, ignore_errors=True)
        tmp_root.mkdir(parents=True, exist_ok=True)

        zip_file = tmp_root / PORTABLE_ASSET_NAME
        extract_dir = tmp_root / "extracted"

        async with httpx.AsyncClient(timeout=180.0, follow_redirects=True) as client:
            async with client.stream("GET", dl_url, headers=HEADERS) as resp:
                resp.raise_for_status()
                with open(zip_file, "wb") as f:
                    async for chunk in resp.aiter_bytes(chunk_size=1024 * 128):
                        f.write(chunk)

        with zipfile.ZipFile(zip_file, "r") as zf:
            zf.extractall(extract_dir)

        # Find directory containing X-JP-Radar.exe inside extracted archive
        exe_candidates = list(extract_dir.rglob("X-JP-Radar.exe"))
        if not exe_candidates:
            raise RuntimeError("Không tìm thấy X-JP-Radar.exe bên trong gói cập nhật.")
        new_app_dir = exe_candidates[0].parent

        # Write detached Windows batch script to swap files safely while preserving user's data/ and .env!
        pid = os.getpid()
        bat_path = tmp_root / "apply_update.bat"
        bat_content = f"""@echo off
chcp 65001 >nul
echo [X-JP Radar Updater] Dang cho ung dung cu dong lai...
:waitloop
tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
if "%ERRORLEVEL%"=="0" (
    timeout /t 1 /nobreak >nul
    goto waitloop
)
echo [X-JP Radar Updater] Dang cap nhat phien ban moi (giu nguyen API key va du lieu)...
robocopy "{new_app_dir}" "{APP_ROOT}" /E /XD data /XF .env /R:3 /W:1 >nul
echo [X-JP Radar Updater] Dang khoi dong lai X-JP-Radar.exe...
start "" "{APP_ROOT / 'X-JP-Radar.exe'}"
timeout /t 2 /nobreak >nul
rmdir /S /Q "{tmp_root}" >nul 2>&1
exit
"""
        bat_path.write_text(bat_content, encoding="utf-8")

        creation_flags = 0
        if os.name == "nt":
            creation_flags = subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS

        subprocess.Popen(
            ["cmd.exe", "/c", str(bat_path)],
            cwd=str(APP_ROOT),
            creationflags=creation_flags,
            close_fds=True,
        )

        # Exit current EXE shortly after sending HTTP response so robocopy can overwrite EXE cleanly
        threading.Thread(target=_exit_soon, args=(1.2,), daemon=True).start()
        return {
            "status": "restarting",
            "new_version": info.get("latest_version"),
            "message": f"Đã tải xong bản v{info.get('latest_version')}! Ứng dụng đang tự cập nhật và khởi động lại sau 5 giây...",
        }

    # --- MODE B: Source / Git checkout update ---
    git_exe = shutil.which("git") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Git" / "cmd" / "git.exe")
    if not Path(git_exe).exists() or not (APP_ROOT / ".git").exists():
        return {
            "status": "manual_download",
            "download_url": info.get("download_url") or info.get("release_url"),
            "new_version": info.get("latest_version"),
            "message": f"Đã có bản mới v{info.get('latest_version')}. Hãy tải trực tiếp từ GitHub Releases.",
        }

    subprocess.run([git_exe, "fetch", "origin"], cwd=str(APP_ROOT), check=True)
    pull = subprocess.run(
        [git_exe, "pull", "--ff-only", "origin", "main"],
        cwd=str(APP_ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    if pull.returncode != 0:
        raise RuntimeError(f"git pull thất bại: {pull.stderr or pull.stdout}")

    return {
        "status": "git_updated",
        "new_version": info.get("latest_version"),
        "message": f"Đã kéo xong mã nguồn v{info.get('latest_version')} từ GitHub! Hãy khởi động lại app để áp dụng.",
    }
