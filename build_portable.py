from __future__ import annotations

import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIST_DIR = ROOT / "dist"
BUILD_DIR = ROOT / "build"
PORTABLE_NAME = "X-JP-Radar-Portable"
PORTABLE_DIR = DIST_DIR / PORTABLE_NAME
ZIP_PATH = DIST_DIR / "X-JP-Radar-Windows-Portable.zip"


def main() -> None:
    if PORTABLE_DIR.exists():
        shutil.rmtree(PORTABLE_DIR)
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",
        "--name",
        PORTABLE_NAME,
        "--add-data",
        f"{ROOT / 'static'};static",
        "--collect-all",
        "certifi",
        "--collect-submodules",
        "google.genai",
        "--hidden-import",
        "uvicorn.logging",
        "--hidden-import",
        "uvicorn.loops",
        "--hidden-import",
        "uvicorn.loops.auto",
        "--hidden-import",
        "uvicorn.protocols",
        "--hidden-import",
        "uvicorn.protocols.http",
        "--hidden-import",
        "uvicorn.protocols.http.auto",
        "--hidden-import",
        "uvicorn.protocols.http.h11_impl",
        "--hidden-import",
        "uvicorn.protocols.http.httptools_impl",
        "--hidden-import",
        "uvicorn.protocols.websockets",
        "--hidden-import",
        "uvicorn.protocols.websockets.auto",
        "--hidden-import",
        "uvicorn.lifespan",
        "--hidden-import",
        "uvicorn.lifespan.on",
        str(ROOT / "run.py"),
    ]
    print("Running PyInstaller...")
    subprocess.run(cmd, check=True, cwd=str(ROOT))

    # Rename exe to clean friendly name
    orig_exe = PORTABLE_DIR / f"{PORTABLE_NAME}.exe"
    clean_exe = PORTABLE_DIR / "X-JP-Radar.exe"
    if orig_exe.exists():
        orig_exe.rename(clean_exe)

    # Create clean empty data folder (never bundle personal API keys!)
    (PORTABLE_DIR / "data").mkdir(parents=True, exist_ok=True)

    # Copy helpful docs & .env.example
    shutil.copy2(ROOT / ".env.example", PORTABLE_DIR / ".env.example")
    (PORTABLE_DIR / "HUONG_DAN_NHANH.txt").write_text(
        """=== X-JP RADAR (BAN PORTABLE - KHONG CAN CAI PYTHON) ===

Cach chay tren bat ky may Windows 10/11 nao:
1. Giai nen toan bo thu muc nay ra may tinh.
2. Nhan dup vao file: X-JP-Radar.exe
3. Trinh duyet se tu dong mo giao dien tai http://127.0.0.1:8088
   (Neu cong 8088 dang ban, tool se tu dong chon cong trong ke tiep.)
4. Bam nut "Cai dat API" o goc tren phai de nhap:
   - Google Gemini API Key (lay mien phi tai https://aistudio.google.com/apikey)
   - X API Key (TwitterAPI.io / X API v2 / RapidAPI / Apify) de lay bai tin soc,
     luot view that (viewCount) va binh luan truc tiep tu nen tang X.

Luu y:
- Giu cua so den mo trong khi dung tool; dong cua so do de tat tool.
- Key API va lich su content cua ban duoc luu rieng trong thu muc data/.
""",
        encoding="utf-8",
    )

    print(f"Creating ZIP: {ZIP_PATH}")
    with zipfile.ZipFile(ZIP_PATH, "w", zipfile.ZIP_DEFLATED) as zf:
        for file_path in PORTABLE_DIR.rglob("*"):
            if file_path.is_file():
                zf.write(file_path, arcname=file_path.relative_to(DIST_DIR))

    size_mb = ZIP_PATH.stat().st_size / (1024 * 1024)
    print(f"[DONE] Portable EXE folder: {PORTABLE_DIR}")
    print(f"[DONE] Portable ZIP ready : {ZIP_PATH} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
