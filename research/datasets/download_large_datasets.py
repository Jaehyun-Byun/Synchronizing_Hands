"""Resume-capable 1-click downloader for optional large Zenodo archives (D04, D08_raw, D09_raw).

Usage:
    uv run python research/datasets/download_large_datasets.py --list
    uv run python research/datasets/download_large_datasets.py --target D04
    uv run python research/datasets/download_large_datasets.py --target D08_raw
    uv run python research/datasets/download_large_datasets.py --target D09_raw
    uv run python research/datasets/download_large_datasets.py --target all
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent

TARGETS = {
    "D04": {
        "desc": "sEMG-MANUS v1 full recordings (8ch Myo sEMG + 10ch IMU + 20ch MANUS finger joints)",
        "size_mb": 567,
        "url": "https://zenodo.org/records/19261324/files/semg-manus-dataset-v1.zip?download=1",
        "dest": BASE / "D04_sEMG_MANUS_Finger_Joints" / "semg-manus-dataset-v1.zip",
    },
    "D08_raw": {
        "desc": "Zenodo 14182446 raw Delsys Trigno sEMG fatigue archive",
        "size_mb": 3147,
        "url": "https://zenodo.org/records/14182446/files/sEMG_data.zip?download=1",
        "dest": BASE / "D08_sEMG_Muscle_Fatigue" / "zenodo_14182446_self_perceived_fatigue" / "sEMG_data.zip",
    },
    "D09_raw": {
        "desc": "BEAR-Labs 27-subject EMG+FMG dataset (4 grasps x 5 loads x 8 limb positions, 2 kHz)",
        "size_mb": 8703,
        "url": "https://zenodo.org/records/15420178/files/Data.zip?download=1",
        "dest": BASE / "D09_BEAR_Labs_EMG_FMG_Load_Posture" / "Data.zip",
    },
}


def download_one(key: str) -> int:
    info = TARGETS[key]
    dest: Path = info["dest"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    print(f"\n[{key}] {info['desc']} (~{info['size_mb']} MB)")
    print(f"  URL : {info['url']}")
    print(f"  DEST: {dest}")
    cmd = ["curl.exe", "-fL", "-C", "-", "--retry", "3", "--retry-delay", "5", "-o", str(dest), info["url"]]
    return subprocess.run(cmd).returncode


def main() -> int:
    ap = argparse.ArgumentParser(description="Download optional large Zenodo datasets with resume support.")
    ap.add_argument("--list", action="store_true", help="List available large archives")
    ap.add_argument("--target", choices=[*TARGETS.keys(), "all"], help="Target dataset key to download")
    args = ap.parse_args()

    if args.list or not args.target:
        print("Available optional large archives:")
        for k, v in TARGETS.items():
            exists = " [ALREADY PRESENT]" if v["dest"].exists() else ""
            print(f"  - {k:8s} (~{v['size_mb']:4d} MB): {v['desc']}{exists}")
        return 0

    keys = list(TARGETS.keys()) if args.target == "all" else [args.target]
    for k in keys:
        rc = download_one(k)
        if rc != 0:
            print(f"Download failed for {k} (exit code {rc}). Re-run the same command to resume.")
            return rc
    print("\nAll requested downloads completed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
