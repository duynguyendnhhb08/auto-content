from __future__ import annotations

import asyncio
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

SOURCE_ASSET_NAME = "X-JP-Radar-CrossPlatform-Source.zip"

HEADERS = {
    "User-Agent": f"X-JP-Radar/{APP_VERSION}",
    "Accept": "application/vnd.github+json",
}

# Shared live update progress state polled by the frontend (/api/update/status)
_UPDATE_STATE: Dict[str, Any] = {
    "in_progress": False,
    "phase": "idle",  # idle | checking | downloading | extracting | installing | restarting | done | error
    "percent": 0,
    "downloaded_mb": 0.0,
    "total_mb": 0.0,
    "target_version": "",
    "message": "",
    "error": "",
}


def get_update_status() -> Dict[str, Any]:
    return {
        **_UPDATE_STATE,
        "current_version": APP_VERSION,
        "is_frozen": bool(getattr(sys, "frozen", False)),
    }


def _set_state(**kwargs: Any) -> None:
    _UPDATE_STATE.update(kwargs)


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

        win_url = ""
        win_name = ""
        win_size = 0
        src_url = ""
        src_name = ""
        src_size = 0

        for a in assets:
            name = str(a.get("name") or "")
            low = name.lower()
            if low == PORTABLE_ASSET_NAME.lower() or (low.endswith(".zip") and "windows" in low):
                win_url = str(a.get("browser_download_url") or "")
                win_name = name
                win_size = int(a.get("size") or 0)
            elif low == SOURCE_ASSET_NAME.lower() or (low.endswith(".zip") and "source" in low):
                src_url = str(a.get("browser_download_url") or "")
                src_name = name
                src_size = int(a.get("size") or 0)

        download_url = win_url if is_frozen else (src_url or win_url)
        asset_name = win_name if is_frozen else (src_name or win_name)
        asset_size = win_size if is_frozen else (src_size or win_size)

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
            "windows_download_url": win_url,
            "source_download_url": src_url,
            "asset_name": asset_name,
            "asset_size": asset_size,
            "update_available": update_avail,
            "is_frozen": is_frozen,
            "repo": GITHUB_REPO,
            "message": (
                f"Đã có phiên bản mới v{latest_ver}!"
                if update_avail
                else f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION})."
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


def _exit_soon(delay: float = 1.4) -> None:
    time.sleep(delay)
    os._exit(0)


def _spawn_windows_updater_bat(
    tmp_root: Path,
    source_dir: Path,
    target_dir: Path,
    relaunch_cmd: str,
) -> None:
    pid = os.getpid()
    bat_path = tmp_root / "apply_update.bat"
    bat_content = f"""@echo off
chcp 65001 >nul
echo [X-JP Radar Updater] Dang cho tien trinh cu (PID {pid}) dong lai...
:waitloop
tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
if "%ERRORLEVEL%"=="0" (
    timeout /t 1 /nobreak >nul
    goto waitloop
)
timeout /t 2 /nobreak >nul
echo [X-JP Radar Updater] Dang cap nhat file phien ban moi (giu nguyen thu muc data/ va .env)...
robocopy "{source_dir}" "{target_dir}" /E /XD data .venv .git dist build /XF .env /R:5 /W:1 >nul
echo [X-JP Radar Updater] Dang khoi dong lai ung dung...
cd /d "{target_dir}"
start "" /D "{target_dir}" {relaunch_cmd}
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
        cwd=str(target_dir),
        creationflags=creation_flags,
        close_fds=True,
    )


async def _download_with_progress(url: str, dest: Path, expected_bytes: int = 0) -> None:
    async with httpx.AsyncClient(timeout=httpx.Timeout(connect=15.0, read=60.0, write=30.0, pool=15.0), follow_redirects=True) as client:
        async with client.stream("GET", url, headers=HEADERS) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("Content-Length") or expected_bytes or 0)
            downloaded = 0
            _set_state(
                phase="downloading",
                percent=2,
                downloaded_mb=0.0,
                total_mb=round(total / (1024 * 1024), 2) if total else 0.0,
                message="Đang tải gói cập nhật từ GitHub Releases...",
            )
            with open(dest, "wb") as f:
                async for chunk in resp.aiter_bytes(chunk_size=1024 * 128):
                    if not chunk:
                        continue
                    f.write(chunk)
                    downloaded += len(chunk)
                    pct = int(min(85, (downloaded / total) * 85)) if total > 0 else 45
                    _set_state(
                        percent=pct,
                        downloaded_mb=round(downloaded / (1024 * 1024), 2),
                        total_mb=round(total / (1024 * 1024), 2) if total else 0.0,
                        message=(
                            f"Đang tải bản cập nhật... {downloaded / (1024*1024):.1f} / {total / (1024*1024):.1f} MB"
                            if total
                            else f"Đang tải bản cập nhật... {downloaded / (1024*1024):.1f} MB"
                        ),
                    )


async def _run_update_worker(info: Dict[str, Any]) -> None:
    try:
        is_frozen = bool(getattr(sys, "frozen", False))
        target_ver = str(info.get("latest_version") or "")
        _set_state(
            in_progress=True,
            phase="downloading",
            percent=1,
            target_version=target_ver,
            error="",
            message=f"Bắt đầu cập nhật lên phiên bản v{target_ver}...",
        )

        # --- MODE A: Frozen Windows Portable EXE self-update ---
        if is_frozen:
            dl_url = info.get("windows_download_url") or info.get("download_url")
            if not dl_url:
                raise RuntimeError(
                    f"Bản release {info.get('tag_name')} chưa có file {PORTABLE_ASSET_NAME}."
                )

            tmp_root = DATA_DIR / "_update_tmp"
            if tmp_root.exists():
                shutil.rmtree(tmp_root, ignore_errors=True)
            tmp_root.mkdir(parents=True, exist_ok=True)

            zip_file = tmp_root / PORTABLE_ASSET_NAME
            extract_dir = tmp_root / "extracted"

            await _download_with_progress(dl_url, zip_file, int(info.get("asset_size") or 0))

            _set_state(phase="extracting", percent=88, message="Đang giải nén phiên bản mới...")
            with zipfile.ZipFile(zip_file, "r") as zf:
                zf.extractall(extract_dir)

            exe_candidates = list(extract_dir.rglob("X-JP-Radar.exe"))
            if not exe_candidates:
                raise RuntimeError("Không tìm thấy X-JP-Radar.exe trong gói cập nhật.")
            new_app_dir = exe_candidates[0].parent

            _set_state(
                phase="restarting",
                percent=96,
                message=f"Đang cài đặt v{target_ver} và tự khởi động lại ứng dụng (giữ nguyên API key & lịch sử)...",
            )

            # Preserve current CLI args (e.g. port) when relaunching
            extra_args = " ".join(f'"{a}"' for a in sys.argv[1:])
            relaunch_cmd = f'"{APP_ROOT / "X-JP-Radar.exe"}" {extra_args}'.strip()
            _spawn_windows_updater_bat(tmp_root, new_app_dir, APP_ROOT, relaunch_cmd)
            threading.Thread(target=_exit_soon, args=(1.4,), daemon=True).start()
            return

        # --- MODE B: Source mode (Git checkout OR Source ZIP) ---
        git_exe = shutil.which("git") or str(
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Git" / "cmd" / "git.exe"
        )
        if Path(git_exe).exists() and (APP_ROOT / ".git").exists():
            _set_state(phase="downloading", percent=35, message="Đang kéo mã nguồn mới nhất từ GitHub (git pull)...")
            await asyncio.to_thread(
                subprocess.run, [git_exe, "fetch", "origin"], cwd=str(APP_ROOT), check=True
            )
            pull = await asyncio.to_thread(
                subprocess.run,
                [git_exe, "pull", "--ff-only", "origin", "main"],
                cwd=str(APP_ROOT),
                capture_output=True,
                text=True,
                check=False,
            )
            if pull.returncode != 0:
                raise RuntimeError(f"git pull thất bại: {(pull.stderr or pull.stdout).strip()}")
        else:
            src_url = info.get("source_download_url") or info.get("download_url")
            if not src_url:
                raise RuntimeError("Không tìm thấy gói mã nguồn trên GitHub Release.")
            tmp_root = DATA_DIR / "_update_tmp"
            if tmp_root.exists():
                shutil.rmtree(tmp_root, ignore_errors=True)
            tmp_root.mkdir(parents=True, exist_ok=True)
            zip_file = tmp_root / SOURCE_ASSET_NAME
            extract_dir = tmp_root / "extracted"
            await _download_with_progress(src_url, zip_file, int(info.get("asset_size") or 0))
            _set_state(phase="extracting", percent=88, message="Đang giải nén và cập nhật mã nguồn...")
            with zipfile.ZipFile(zip_file, "r") as zf:
                zf.extractall(extract_dir)
            run_candidates = list(extract_dir.rglob("run.py"))
            if not run_candidates:
                raise RuntimeError("Không tìm thấy run.py trong gói mã nguồn.")
            src_root = run_candidates[0].parent
            for item in src_root.iterdir():
                if item.name in ("data", ".env", ".venv", ".git"):
                    continue
                dest = APP_ROOT / item.name
                if item.is_dir():
                    shutil.copytree(item, dest, dirs_exist_ok=True)
                else:
                    shutil.copy2(item, dest)
            shutil.rmtree(tmp_root, ignore_errors=True)

        # Install any newly added requirements cleanly
        _set_state(phase="installing", percent=92, message="Đang kiểm tra thư viện Python...")
        await asyncio.to_thread(
            subprocess.run,
            [sys.executable, "-m", "pip", "install", "-q", "-r", str(APP_ROOT / "requirements.txt")],
            cwd=str(APP_ROOT),
            check=False,
        )

        # Relaunch Python server cleanly!
        _set_state(
            phase="restarting",
            percent=97,
            message=f"Đã cập nhật v{target_ver}! Đang tự khởi động lại server...",
        )
        if os.name == "nt":
            tmp_root = DATA_DIR / "_update_tmp"
            tmp_root.mkdir(parents=True, exist_ok=True)
            args_str = " ".join(f'"{a}"' for a in sys.argv[1:])
            relaunch_cmd = f'"{sys.executable}" "{APP_ROOT / "run.py"}" {args_str}'.strip()
            pid = os.getpid()
            bat_path = tmp_root / "restart_server.bat"
            bat_path.write_text(
                f"""@echo off
:waitloop
tasklist /FI "PID eq {pid}" 2>NUL | find /I "{pid}" >NUL
if "%ERRORLEVEL%"=="0" (
    timeout /t 1 /nobreak >nul
    goto waitloop
)
cd /d "{APP_ROOT}"
start "" /B {relaunch_cmd}
timeout /t 2 /nobreak >nul
rmdir /S /Q "{tmp_root}" >nul 2>&1
exit
""",
                encoding="utf-8",
            )
            subprocess.Popen(
                ["cmd.exe", "/c", str(bat_path)],
                cwd=str(APP_ROOT),
                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.DETACHED_PROCESS,
                close_fds=True,
            )
            threading.Thread(target=_exit_soon, args=(1.2,), daemon=True).start()
        else:
            _set_state(
                in_progress=False,
                phase="done",
                percent=100,
                message=f"Đã cập nhật xong v{target_ver}! Hãy khởi động lại app.",
            )
    except Exception as exc:
        _set_state(
            in_progress=False,
            phase="error",
            error=str(exc),
            message=f"Cập nhật thất bại: {exc}",
        )


async def apply_update() -> Dict[str, Any]:
    if _UPDATE_STATE.get("in_progress"):
        return {
            "status": "in_progress",
            "message": _UPDATE_STATE.get("message") or "Đang tiến hành cập nhật...",
        }

    info = await check_for_updates()
    if not info.get("ok"):
        raise RuntimeError(info.get("error") or "Không kiểm tra được bản cập nhật.")
    if not info.get("update_available"):
        return {
            "status": "up_to_date",
            "message": f"Bạn đang dùng phiên bản mới nhất (v{APP_VERSION}).",
        }

    # Launch background update task so frontend can poll real-time progress via /api/update/status!
    asyncio.create_task(_run_update_worker(info))
    return {
        "status": "started",
        "new_version": info.get("latest_version"),
        "message": f"Đang tải và cập nhật lên phiên bản v{info.get('latest_version')}...",
    }
