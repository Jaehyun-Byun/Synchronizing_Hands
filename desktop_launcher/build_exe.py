"""SynchronizingHands.exe 독립 실행형(PyInstaller --onefile) 빌드 스크립트.

실행:
    uv run python desktop_launcher/build_exe.py
결과물:
    dist/SynchronizingHands.exe
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEP = ";" if os.name == "nt" else ":"


def add_data_arg(src: Path, dst: str) -> str:
    return f"{src}{SEP}{dst}"


def main() -> None:
    launcher = ROOT / "desktop_launcher" / "launcher.py"
    datas = [
        (ROOT / "app" / "dashboard", "app/dashboard"),
        (ROOT / "app" / "hub" / "action_groups.json", "app/hub"),
        (ROOT / "app" / "data" / "reports", "app/data/reports"),
        (ROOT / "firmware" / "armband_sender" / "armband_sender.ino", "firmware/armband_sender"),
        (ROOT / "firmware" / "diagnostics" / "check_wiring" / "check_wiring.ino", "firmware/diagnostics/check_wiring"),
        (ROOT / "firmware" / "diagnostics" / "lcd_gc9a01_test" / "lcd_gc9a01_test.ino", "firmware/diagnostics/lcd_gc9a01_test"),
        (ROOT / "firmware" / "diagnostics" / "test_imu_only" / "test_imu_only.ino", "firmware/diagnostics/test_imu_only"),
    ]
    hidden_imports = [
        "sklearn.discriminant_analysis",
        "sklearn.ensemble",
        "sklearn.metrics",
        "sklearn.tree",
        "sklearn.utils._typedefs",
        "sklearn.utils._heap",
        "sklearn.utils._sorting",
        "sklearn.utils._vector_sentinel",
        "sklearn.neighbors._partition_nodes",
        "scipy.signal",
        "scipy.special._cdflib",
        "serial",
        "serial.tools.list_ports",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "SynchronizingHands",
        "--paths",
        str(ROOT),
        "--distpath",
        str(ROOT / "dist"),
        "--workpath",
        str(ROOT / "build" / "pyinstaller"),
        "--specpath",
        str(ROOT / "build"),
        "--collect-submodules",
        "app",
    ]
    for src, dst in datas:
        if not src.exists():
            raise FileNotFoundError(f"번들 대상이 없습니다: {src}")
        cmd.extend(["--add-data", add_data_arg(src, dst)])
    for mod in hidden_imports:
        cmd.extend(["--hidden-import", mod])

    cmd.append(str(launcher))

    print("PyInstaller 빌드 시작...")
    print(" ".join(cmd))
    subprocess.run(cmd, cwd=str(ROOT), check=True)

    exe = ROOT / "dist" / "SynchronizingHands.exe"
    size_mb = exe.stat().st_size / (1024 * 1024)
    print(f"\n빌드 완료: {exe} ({size_mb:.1f} MB)")


if __name__ == "__main__":
    main()
