"""Synchronizing Hands — 원클릭 GUI 런처 (허브 + USB 시리얼 브리지 + 대시보드 + ESP32 Wi-Fi/펌웨어 자동 업로드).

개발 실행:
    uv run python desktop_launcher/launcher.py
EXE 빌드:
    uv run python desktop_launcher/build_exe.py
"""

from __future__ import annotations

import argparse
import json
import math
import os
import queue
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk
from typing import Callable, Dict, List, Optional, Tuple
import webbrowser

# 프로젝트 루트를 sys.path 에 추가 (tools/launcher.py 직접 실행 지원)
if not getattr(sys, "frozen", False):
    _PROJ = Path(__file__).resolve().parents[1]
    if str(_PROJ) not in sys.path:
        sys.path.insert(0, str(_PROJ))

from app.hub.core import Hub
from app.hub.dashboard_view import detect_local_ip
from app.hub.server import serve

try:
    import serial
    from serial.tools import list_ports
except ImportError:  # pragma: no cover
    serial = None
    list_ports = None

APP_TITLE = "Synchronizing Hands 런처"
DEFAULT_PORT = 8765
E2_HEADER = b"E2\x01\x01"
E2_SIZE = 154
ESP32_FQBN = "esp32:esp32:esp32"
ESP32_INDEX_URL = "https://raw.githubusercontent.com/espressif/arduino-esp32/gh-pages/package_esp32_index.json"
ESP32_USB_VIDS = {0x1A86, 0x10C4, 0x0403, 0x303A}  # CH340, CP210x, FTDI, ESP32 native USB

SKETCHES: Tuple[Tuple[str, str], ...] = (
    ("armband_sender", "armband_sender (실시간 암밴드 송신기 · 기본)"),
    ("check_wiring", "check_wiring (EMG/FSR/IMU 배선 점검)"),
    ("lcd_gc9a01_test", "lcd_gc9a01_test (보조자 원형 LCD 테스트)"),
    ("test_imu_only", "test_imu_only (IMU 단독 점검)"),
)


def sketch_rel_dir(sketch_name: str) -> Path:
    """메인 펌웨어는 firmware/<name>, 점검용 스케치는 firmware/diagnostics/<name>."""
    if sketch_name == "armband_sender":
        return Path("firmware") / sketch_name
    return Path("firmware") / "diagnostics" / sketch_name


# ───────────────────────── 경로 유틸 (개발 / PyInstaller 공용) ─────────────────────────

def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def bundle_root() -> Path:
    """읽기 전용 번들 리소스 루트 (개발: 레포 루트, EXE: sys._MEIPASS)."""
    if is_frozen():
        return Path(getattr(sys, "_MEIPASS"))
    return Path(__file__).resolve().parents[1]


def runtime_root() -> Path:
    """영구 사용자 파일이 저장되는 기준 루트 (개발: 레포 루트, EXE: exe가 있는 폴더)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


def default_data_dir() -> Path:
    if is_frozen():
        return runtime_root() / "data"
    return runtime_root() / "app" / "data"


def ensure_data_dir(data_dir: Path) -> Path:
    """data 폴더 구조를 만들고 번들된 시뮬 리포트가 없으면 복사한다."""
    for sub in ("calib", "sessions", "models", "reports"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    src_reports = bundle_root() / "app" / "data" / "reports"
    dst_reports = data_dir / "reports"
    if src_reports.exists():
        for md in src_reports.glob("*.md"):
            target = dst_reports / md.name
            if not target.exists():
                try:
                    shutil.copy2(md, target)
                except OSError:
                    pass
    return data_dir


def resolve_sketch_dir(sketch_name: str) -> Path:
    """컴파일·업로드에 사용할 쓰기 가능한 스케치 폴더를 준비한다."""
    rel = sketch_rel_dir(sketch_name)
    if not is_frozen():
        return runtime_root() / rel
    # EXE 모드에서는 exe 옆 esp32_sketches/<name> 에 번들 .ino 를 동기화
    dst = runtime_root() / "esp32_sketches" / sketch_name
    src = bundle_root() / rel
    dst.mkdir(parents=True, exist_ok=True)
    if src.exists():
        for f in src.iterdir():
            if f.is_file() and f.name != "wifi_config.h":
                shutil.copy2(f, dst / f.name)
    return dst


def escape_c_str(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "").replace("\n", "")


def write_wifi_config_h(sketch_dir: Path, creds: List[Tuple[str, str]], fallback_pc_ip: str) -> Path:
    """esp32/armband_sender/wifi_config.h 를 생성한다."""
    valid = [(ssid.strip(), pw) for ssid, pw in creds if ssid.strip()]
    if not valid:
        raise ValueError("최소 1개 이상의 2.4GHz Wi-Fi 이름(SSID)을 입력하세요.")
    entries = "\n".join(
        f'  {{"{escape_c_str(ssid)}", "{escape_c_str(pw)}"}},' for ssid, pw in valid
    )
    ip_str = escape_c_str(fallback_pc_ip.strip() or detect_local_ip())
    content = (
        "// Synchronizing Hands 런처가 자동 생성한 Wi-Fi 설정 파일\n"
        "#pragma once\n\n"
        "struct WifiCred {\n"
        "  const char* ssid;\n"
        "  const char* pass;\n"
        "};\n\n"
        "static const WifiCred WIFI_LIST[] = {\n"
        f"{entries}\n"
        "};\n"
        "static const int WIFI_LIST_COUNT = sizeof(WIFI_LIST) / sizeof(WIFI_LIST[0]);\n"
        f'static const char* FALLBACK_PC_IP = "{ip_str}";\n'
    )
    sketch_dir.mkdir(parents=True, exist_ok=True)
    out = sketch_dir / "wifi_config.h"
    out.write_text(content, encoding="utf-8")
    return out


# ───────────────────────── COM 포트 & Arduino CLI 탐색 ─────────────────────────

def list_serial_ports() -> List[Dict[str, object]]:
    if list_ports is None:
        return []
    out: List[Dict[str, object]] = []
    for p in list_ports.comports():
        vid = p.vid or 0
        is_esp = vid in ESP32_USB_VIDS
        desc = p.description or "Serial Port"
        out.append({
            "device": p.device,
            "description": desc,
            "vid": vid,
            "is_esp": is_esp,
            "label": f"{p.device} — {desc}" + (" [ESP32 권장]" if is_esp else ""),
        })
    out.sort(key=lambda x: (not x["is_esp"], str(x["device"])))
    return out


def find_arduino_cli() -> Optional[str]:
    candidates = [
        shutil.which("arduino-cli"),
        str(runtime_root() / "arduino-cli.exe"),
        r"C:\Program Files\Arduino CLI\arduino-cli.exe",
        r"C:\Program Files (x86)\Arduino CLI\arduino-cli.exe",
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Arduino CLI" / "arduino-cli.exe"),
        str(Path(os.environ.get("LOCALAPPDATA", "")) / "Arduino15" / "arduino-cli.exe"),
    ]
    for c in candidates:
        if c and Path(c).is_file():
            return str(Path(c))
    return None


def _subprocess_kwargs() -> dict:
    kw: dict = {
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if os.name == "nt":
        kw["creationflags"] = subprocess.CREATE_NO_WINDOW
    return kw


def run_cli_stream(cmd: List[str], log_fn: Callable[[str], None]) -> int:
    log_fn(f"$ {' '.join(cmd)}")
    proc = subprocess.Popen(cmd, **_subprocess_kwargs())
    assert proc.stdout is not None
    for line in proc.stdout:
        text = line.rstrip("\r\n")
        if text:
            log_fn(f"  {text}")
    return proc.wait()


# ───────────────────────── USB 시리얼 → UDP 6100 자동 브리지 ─────────────────────────

class UsbBridgeWorker:
    """ESP32 가 Wi-Fi 실패 시 USB 시리얼로 보내는 'E2' 패킷을 127.0.0.1:6100 으로 중계한다."""

    def __init__(self, target_port: int = 6100, log_fn: Optional[Callable[[str], None]] = None) -> None:
        self.target_port = target_port
        self.log_fn = log_fn or (lambda _m: None)
        self._stop = threading.Event()
        self._pause = threading.Event()
        self._enabled = True
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self.connected_port: Optional[str] = None
        self.pkt_rate: float = 0.0
        self.status_text: str = "대기 중"
        self._ser_closed_evt = threading.Event()
        self._ser_closed_evt.set()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name="usb-bridge")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._ser_closed_evt.wait(timeout=1.5)

    def set_enabled(self, on: bool) -> None:
        with self._lock:
            self._enabled = on
        if not on:
            self._ser_closed_evt.wait(timeout=1.5)

    def pause_for_upload(self) -> None:
        self._pause.set()
        self._ser_closed_evt.wait(timeout=2.0)

    def resume_after_upload(self) -> None:
        self._pause.clear()

    def _pick_esp_port(self) -> Optional[str]:
        for info in list_serial_ports():
            if info["is_esp"]:
                return str(info["device"])
        return None

    def _run(self) -> None:
        if serial is None:
            self.status_text = "pyserial 미설치"
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            while not self._stop.is_set():
                with self._lock:
                    en = self._enabled
                if not en or self._pause.is_set():
                    self.connected_port = None
                    self.pkt_rate = 0.0
                    self.status_text = "일시정지 (업로드 중)" if self._pause.is_set() else "꺼짐"
                    time.sleep(0.25)
                    continue

                port = self._pick_esp_port()
                if port is None:
                    self.connected_port = None
                    self.pkt_rate = 0.0
                    self.status_text = "ESP32 USB 미연결"
                    time.sleep(1.0)
                    continue

                try:
                    ser = serial.Serial()
                    ser.port = port
                    ser.baudrate = 115200
                    ser.timeout = 0.05
                    ser.dtr = False
                    ser.rts = False
                    ser.open()
                except Exception:
                    self.connected_port = None
                    self.status_text = f"{port} 사용 중 / 대기"
                    time.sleep(1.0)
                    continue

                self._ser_closed_evt.clear()
                self.connected_port = port
                self.status_text = f"{port} 감시 중"
                self.log_fn(f"[USB 브리지] {port} 연결 감시 시작 -> 127.0.0.1:{self.target_port}")
                buf = bytearray()
                count = 0
                mark = time.monotonic()
                try:
                    with ser:
                        while not self._stop.is_set() and not self._pause.is_set():
                            with self._lock:
                                if not self._enabled:
                                    break
                            chunk = ser.read(E2_SIZE)
                            if chunk:
                                buf += chunk
                                while (idx := buf.find(E2_HEADER)) >= 0 and len(buf) - idx >= E2_SIZE:
                                    sock.sendto(bytes(buf[idx : idx + E2_SIZE]), ("127.0.0.1", self.target_port))
                                    del buf[: idx + E2_SIZE]
                                    count += 1
                                if len(buf) > 4 * E2_SIZE:
                                    del buf[:-E2_SIZE]
                            now = time.monotonic()
                            if now - mark >= 2.0:
                                self.pkt_rate = count / (now - mark)
                                self.status_text = (
                                    f"{port} 중계 중 ({self.pkt_rate:.0f} pkt/s)"
                                    if self.pkt_rate >= 1.0
                                    else f"{port} 연결됨 (Wi-Fi/대기)"
                                )
                                count = 0
                                mark = now
                except Exception as e:
                    self.log_fn(f"[USB 브리지] {port} 연결 끊김: {e}")
                finally:
                    self.connected_port = None
                    self.pkt_rate = 0.0
                    self._ser_closed_evt.set()
                    time.sleep(0.5)
        finally:
            sock.close()


# ───────────────────────── GUI 런처 앱 ─────────────────────────

class LauncherApp:
    def __init__(self, root: tk.Tk, port: int = DEFAULT_PORT, auto_open: bool = True, start_source: str = "live") -> None:
        self.root = root
        self.port = port
        self.auto_open = auto_open
        self.start_source = start_source
        self.data_dir = ensure_data_dir(default_data_dir())
        self.settings_file = self.data_dir / "launcher_settings.json"

        self.log_q: queue.Queue[str] = queue.Queue(maxsize=2000)
        self.hub: Optional[Hub] = None
        self.srv = None
        self.srv_thread: Optional[threading.Thread] = None
        self.bridge = UsbBridgeWorker(target_port=6100, log_fn=self.log)
        self.busy_flash = False
        self.port_items: List[Dict[str, object]] = []
        self._live_lock = threading.Lock()
        self._live = {
            "last_t": 0.0,
            "fmg": [0.0, 0.0, 0.0, 0.0],
            "emg": [0.0, 0.0],
            "imu_ok": False,
            "roll": 0.0,
            "pitch": 0.0,
        }

        self._configure_window()
        self._build_ui()
        self._load_settings()
        self.refresh_ports()
        self.root.after(120, self._poll_logs)
        self.root.after(200, self._boot_services)
        self.root.after(250, self._poll_status)
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    def _configure_window(self) -> None:
        self.root.title(APP_TITLE)
        self.root.geometry("820x690")
        self.root.minsize(740, 620)
        self.root.configure(bg="#f4f6fa")

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        base_font = ("Malgun Gothic", 9)
        style.configure(".", font=base_font, background="#f4f6fa", foreground="#111827")
        style.configure("TFrame", background="#f4f6fa")
        style.configure("Card.TFrame", background="#ffffff", relief="solid", borderwidth=1)
        style.configure("Card.TLabel", background="#ffffff", foreground="#111827")
        style.configure("Muted.TLabel", background="#ffffff", foreground="#6b7280", font=("Malgun Gothic", 8))
        style.configure("Head.TLabel", background="#ffffff", foreground="#0f172a", font=("Malgun Gothic", 10, "bold"))
        style.configure("Title.TLabel", background="#f4f6fa", foreground="#0f172a", font=("Malgun Gothic", 14, "bold"))
        style.configure("Sub.TLabel", background="#f4f6fa", foreground="#475569", font=("Malgun Gothic", 9))
        style.configure("Accent.TButton", font=("Malgun Gothic", 9, "bold"), padding=(12, 6))
        style.configure("TButton", padding=(10, 5))
        style.configure("Card.TCheckbutton", background="#ffffff")

    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=14)
        outer.pack(fill="both", expand=True)

        # ── 헤더 ──
        hdr = ttk.Frame(outer)
        hdr.pack(fill="x", pady=(0, 10))
        left_h = ttk.Frame(hdr)
        left_h.pack(side="left", fill="x", expand=True)
        ttk.Label(left_h, text="Synchronizing Hands", style="Title.TLabel").pack(anchor="w")
        ttk.Label(left_h, text="ESP32 암밴드 자동 연결 · PC 허브 · 웹 대시보드 통합 런처", style="Sub.TLabel").pack(anchor="w")

        self.btn_open_web = ttk.Button(hdr, text="웹 대시보드 열기", style="Accent.TButton", command=self.open_dashboard)
        self.btn_open_web.pack(side="right", padx=(6, 0))
        ttk.Button(hdr, text="데이터 폴더", command=self.open_data_dir).pack(side="right")

        # ── 카드 1: 허브 & 실시간 연결 상태 ──
        c1 = ttk.Frame(outer, style="Card.TFrame", padding=12)
        c1.pack(fill="x", pady=(0, 10))

        top1 = ttk.Frame(c1, style="Card.TFrame")
        top1.configure(borderwidth=0, relief="flat")
        top1.pack(fill="x", pady=(0, 8))
        ttk.Label(top1, text="1. PC 허브 및 실시간 연결", style="Head.TLabel").pack(side="left")
        self.var_hub_badge = tk.StringVar(value="시작 준비 중...")
        self.lbl_hub_badge = tk.Label(
            top1, textvariable=self.var_hub_badge, bg="#e2e8f0", fg="#0f172a",
            font=("Malgun Gothic", 8, "bold"), padx=8, pady=2
        )
        self.lbl_hub_badge.pack(side="right")

        grid1 = ttk.Frame(c1, style="Card.TFrame")
        grid1.configure(borderwidth=0, relief="flat")
        grid1.pack(fill="x", pady=(0, 8))
        for col in range(4):
            grid1.columnconfigure(col, weight=1)

        self.var_url = tk.StringVar(value=f"http://127.0.0.1:{self.port}/")
        self.var_pc_ip = tk.StringVar(value=detect_local_ip())
        self.var_sensor = tk.StringVar(value="대기 중 (0.0 Hz)")
        self.var_bridge = tk.StringVar(value="초기화 중...")

        self._kv(grid1, 0, "대시보드 주소", self.var_url)
        self._kv(grid1, 1, "PC 로컬 IP (Wi-Fi)", self.var_pc_ip)
        self._kv(grid1, 2, "센서 수신 상태", self.var_sensor)
        self._kv(grid1, 3, "USB 자동 브리지", self.var_bridge)

        ctrl1 = ttk.Frame(c1, style="Card.TFrame")
        ctrl1.configure(borderwidth=0, relief="flat")
        ctrl1.pack(fill="x")
        ttk.Label(ctrl1, text="입력 소스:", style="Card.TLabel").pack(side="left", padx=(0, 6))
        ttk.Button(ctrl1, text="실제 ESP32 (Live)", command=lambda: self.switch_source("live")).pack(side="left", padx=(0, 4))
        ttk.Button(ctrl1, text="가상 시뮬레이터 (Sim)", command=lambda: self.switch_source("sim")).pack(side="left", padx=(0, 12))

        self.var_bridge_en = tk.BooleanVar(value=True)
        ttk.Checkbutton(
            ctrl1, text="USB 시리얼 자동 브리지 (Wi-Fi 미연결 시)", variable=self.var_bridge_en,
            style="Card.TCheckbutton", command=self._toggle_bridge
        ).pack(side="left")

        # 실시간 연결·센서 배지 줄 (0.25초마다 자동 갱신)
        strip = tk.Frame(c1, bg="#f8fafc", highlightbackground="#e2e8f0", highlightthickness=1, padx=8, pady=6)
        strip.pack(fill="x", pady=(8, 0))
        self.lbl_live_wifi = tk.Label(strip, text="● ESP32 미연결 (0 Hz)", bg="#fee2e2", fg="#991b1b",
                                      font=("Malgun Gothic", 9, "bold"), padx=8, pady=2)
        self.lbl_live_wifi.pack(side="left", padx=(0, 6))
        self.lbl_live_imu = tk.Label(strip, text="IMU OFF", bg="#fee2e2", fg="#991b1b",
                                     font=("Consolas", 9, "bold"), padx=8, pady=2)
        self.lbl_live_imu.pack(side="left", padx=(0, 8))
        self.lbl_live_fsr = []
        for i in range(4):
            lb = tk.Label(strip, text=f"F{i + 1}: 0", bg="#f1f5f9", fg="#334155",
                          font=("Consolas", 9, "bold"), padx=6, pady=2)
            lb.pack(side="left", padx=(0, 4))
            self.lbl_live_fsr.append(lb)
        self.lbl_live_emg = []
        for i in range(2):
            lb = tk.Label(strip, text=f"E{i + 1}: 0", bg="#f1f5f9", fg="#334155",
                          font=("Consolas", 9), padx=6, pady=2)
            lb.pack(side="left", padx=(4 if i == 0 else 0, 4))
            self.lbl_live_emg.append(lb)

        # ── 카드 2: 선택적 ESP32 Wi-Fi & 펌웨어 세팅 ──
        c2 = ttk.Frame(outer, style="Card.TFrame", padding=12)
        c2.pack(fill="x", pady=(0, 10))

        top2 = ttk.Frame(c2, style="Card.TFrame")
        top2.configure(borderwidth=0, relief="flat")
        top2.pack(fill="x", pady=(0, 8))
        ttk.Label(top2, text="2. ESP32 Wi-Fi 설정 및 펌웨어 업로드 (선택 · 필요 시에만 실행)", style="Head.TLabel").pack(side="left")
        self.var_cli_status = tk.StringVar(value="")
        ttk.Label(top2, textvariable=self.var_cli_status, style="Muted.TLabel").pack(side="right")

        form = ttk.Frame(c2, style="Card.TFrame")
        form.configure(borderwidth=0, relief="flat")
        form.pack(fill="x", pady=(0, 8))
        form.columnconfigure(1, weight=1)
        form.columnconfigure(3, weight=1)

        self.var_ssid1 = tk.StringVar()
        self.var_pass1 = tk.StringVar()
        self.var_ssid2 = tk.StringVar()
        self.var_pass2 = tk.StringVar()
        self.var_fallback_ip = tk.StringVar(value=detect_local_ip())
        self.var_sketch = tk.StringVar(value=SKETCHES[0][1])
        self.var_com = tk.StringVar()

        ttk.Label(form, text="Wi-Fi 1 (2.4GHz):", style="Card.TLabel").grid(row=0, column=0, sticky="w", pady=3, padx=(0, 6))
        ttk.Entry(form, textvariable=self.var_ssid1).grid(row=0, column=1, sticky="ew", pady=3, padx=(0, 10))
        ttk.Label(form, text="비밀번호 1:", style="Card.TLabel").grid(row=0, column=2, sticky="w", pady=3, padx=(0, 6))
        ttk.Entry(form, textvariable=self.var_pass1, show="•").grid(row=0, column=3, sticky="ew", pady=3)

        ttk.Label(form, text="Wi-Fi 2 (선택/핫스팟):", style="Card.TLabel").grid(row=1, column=0, sticky="w", pady=3, padx=(0, 6))
        ttk.Entry(form, textvariable=self.var_ssid2).grid(row=1, column=1, sticky="ew", pady=3, padx=(0, 10))
        ttk.Label(form, text="비밀번호 2:", style="Card.TLabel").grid(row=1, column=2, sticky="w", pady=3, padx=(0, 6))
        ttk.Entry(form, textvariable=self.var_pass2, show="•").grid(row=1, column=3, sticky="ew", pady=3)

        ttk.Label(form, text="허브 PC IP (백업):", style="Card.TLabel").grid(row=2, column=0, sticky="w", pady=3, padx=(0, 6))
        ip_row = ttk.Frame(form, style="Card.TFrame")
        ip_row.configure(borderwidth=0, relief="flat")
        ip_row.grid(row=2, column=1, sticky="ew", pady=3, padx=(0, 10))
        ttk.Entry(ip_row, textvariable=self.var_fallback_ip).pack(side="left", fill="x", expand=True)
        ttk.Button(ip_row, text="자동", width=5, command=self._refresh_ip).pack(side="left", padx=(4, 0))

        ttk.Label(form, text="업로드 스케치:", style="Card.TLabel").grid(row=2, column=2, sticky="w", pady=3, padx=(0, 6))
        self.cb_sketch = ttk.Combobox(form, textvariable=self.var_sketch, state="readonly", values=[label for _, label in SKETCHES])
        self.cb_sketch.grid(row=2, column=3, sticky="ew", pady=3)

        ttk.Label(form, text="ESP32 USB 포트:", style="Card.TLabel").grid(row=3, column=0, sticky="w", pady=3, padx=(0, 6))
        com_row = ttk.Frame(form, style="Card.TFrame")
        com_row.configure(borderwidth=0, relief="flat")
        com_row.grid(row=3, column=1, columnspan=3, sticky="ew", pady=3)
        self.cb_com = ttk.Combobox(com_row, textvariable=self.var_com, state="readonly")
        self.cb_com.pack(side="left", fill="x", expand=True)
        ttk.Button(com_row, text="포트 새로고침", command=self.refresh_ports).pack(side="left", padx=(6, 0))

        act2 = ttk.Frame(c2, style="Card.TFrame")
        act2.configure(borderwidth=0, relief="flat")
        act2.pack(fill="x")
        self.btn_upload = ttk.Button(
            act2, text="Wi-Fi 저장 + ESP32 컴파일·업로드", style="Accent.TButton", command=self.start_flash_esp32
        )
        self.btn_upload.pack(side="left", padx=(0, 6))
        self.btn_save_wifi = ttk.Button(act2, text="Wi-Fi 설정만 저장", command=self.save_wifi_only)
        self.btn_save_wifi.pack(side="left", padx=(0, 6))
        self.btn_serial_peek = ttk.Button(act2, text="시리얼 출력 확인 (5초)", command=self.peek_serial_output)
        self.btn_serial_peek.pack(side="left", padx=(0, 6))
        self.btn_install_cli = ttk.Button(act2, text="Arduino CLI 자동 설치", command=self.install_arduino_cli)
        self.btn_install_cli.pack(side="right")

        # ── 카드 3: 실시간 실행 로그 ──
        c3 = ttk.Frame(outer, style="Card.TFrame", padding=10)
        c3.pack(fill="both", expand=True)

        top3 = ttk.Frame(c3, style="Card.TFrame")
        top3.configure(borderwidth=0, relief="flat")
        top3.pack(fill="x", pady=(0, 6))
        ttk.Label(top3, text="실행 로그", style="Head.TLabel").pack(side="left")
        ttk.Button(top3, text="로그 지우기", command=self._clear_log).pack(side="right")

        self.txt_log = scrolledtext.ScrolledText(
            c3, height=12, font=("Consolas", 9), bg="#0f172a", fg="#e2e8f0",
            insertbackground="#ffffff", relief="flat", wrap="word", state="disabled"
        )
        self.txt_log.pack(fill="both", expand=True)

    def _kv(self, parent: ttk.Frame, col: int, title: str, var: tk.StringVar) -> None:
        box = ttk.Frame(parent, style="Card.TFrame")
        box.configure(borderwidth=0, relief="flat")
        box.grid(row=0, column=col, sticky="ew", padx=(0 if col == 0 else 8, 0))
        ttk.Label(box, text=title, style="Muted.TLabel").pack(anchor="w")
        ttk.Label(box, textvariable=var, style="Card.TLabel", font=("Malgun Gothic", 9, "bold")).pack(anchor="w")

    # ───────── 로깅 & 설정 저장/복원 ─────────

    def log(self, msg: str) -> None:
        ts = time.strftime("%H:%M:%S")
        try:
            self.log_q.put_nowait(f"[{ts}] {msg}")
        except queue.Full:
            pass

    def _poll_logs(self) -> None:
        lines: List[str] = []
        for _ in range(80):
            try:
                lines.append(self.log_q.get_nowait())
            except queue.Empty:
                break
        if lines:
            self.txt_log.configure(state="normal")
            self.txt_log.insert("end", "\n".join(lines) + "\n")
            self.txt_log.see("end")
            self.txt_log.configure(state="disabled")
        self.root.after(120, self._poll_logs)

    def _clear_log(self) -> None:
        self.txt_log.configure(state="normal")
        self.txt_log.delete("1.0", "end")
        self.txt_log.configure(state="disabled")

    def _load_settings(self) -> None:
        if not self.settings_file.exists():
            return
        try:
            d = json.loads(self.settings_file.read_text(encoding="utf-8"))
        except Exception:
            return
        self.var_ssid1.set(d.get("ssid1", ""))
        self.var_pass1.set(d.get("pass1", ""))
        self.var_ssid2.set(d.get("ssid2", ""))
        self.var_pass2.set(d.get("pass2", ""))
        if d.get("fallback_ip"):
            self.var_fallback_ip.set(d["fallback_ip"])
        self.var_bridge_en.set(bool(d.get("bridge_enabled", True)))
        self.bridge.set_enabled(self.var_bridge_en.get())

    def _save_settings(self) -> None:
        d = {
            "ssid1": self.var_ssid1.get().strip(),
            "pass1": self.var_pass1.get(),
            "ssid2": self.var_ssid2.get().strip(),
            "pass2": self.var_pass2.get(),
            "fallback_ip": self.var_fallback_ip.get().strip(),
            "bridge_enabled": bool(self.var_bridge_en.get()),
        }
        try:
            self.settings_file.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    # ───────── 허브 & 브리지 부팅 ─────────

    def _boot_services(self) -> None:
        cli = find_arduino_cli()
        self.var_cli_status.set("arduino-cli 준비됨" if cli else "arduino-cli 미설치 (업로드 시 설치 필요)")
        if cli:
            self.btn_install_cli.pack_forget()

        self.log(f"데이터 폴더: {self.data_dir}")
        self.log(f"PC 로컬 IP: {self.var_pc_ip.get()}")
        try:
            self.hub = Hub(self.data_dir, udp=True)
            self.hub.taps.append(self._on_tap)
            if self.hub.finder_error:
                self.log(f"경고 (UDP 6002): {self.hub.finder_error}")
            if self.hub.display.error:
                self.log(f"경고 (UDP 6101): {self.hub.display.error}")

            r = self.hub.set_source(self.start_source)
            if not r.get("ok"):
                self.log(f"입력 시작 경고 ({self.start_source}): {r.get('error')}")
            else:
                self.log(f"입력 소스 시작됨: {self.start_source} (UDP 6100 대기)")

            self.srv = serve(self.hub, host="127.0.0.1", port=self.port)
            self.srv_thread = threading.Thread(target=self.srv.serve_forever, daemon=True, name="hub-http")
            self.srv_thread.start()
            self.log(f"웹 대시보드 서버 시작됨: http://127.0.0.1:{self.port}/")
            self.var_hub_badge.set("허브 실행 중")
            self.lbl_hub_badge.configure(bg="#dcfce7", fg="#166534")
        except OSError as e:
            self.log(f"허브 시작 실패 (포트 {self.port} 또는 UDP 사용 중): {e}")
            self.var_hub_badge.set("포트 충돌")
            self.lbl_hub_badge.configure(bg="#fee2e2", fg="#991b1b")
            messagebox.showwarning(
                APP_TITLE,
                f"이미 다른 Synchronizing Hands 허브가 실행 중이거나 포트({self.port})가 사용 중입니다.\n\n세부 오류: {e}",
            )
            return

        self.bridge.set_enabled(self.var_bridge_en.get())
        self.bridge.start()

        if self.auto_open:
            self.root.after(350, self.open_dashboard)

    def _on_tap(self, pkt, _fr, _kind: str) -> None:
        fr = pkt.slow_frames[-1]
        fmg = fr["fmg"]
        ax, ay, az = fr["acc_g"]
        gx, gy, gz = fr["gyro_dps"]
        imu_ok = (abs(ax) + abs(ay) + abs(az) + abs(gx) + abs(gy) + abs(gz)) > 0.02
        roll = math.degrees(math.atan2(-ax, max(1e-4, math.hypot(ay, az)))) if imu_ok else 0.0
        pitch = math.degrees(math.atan2(ay, max(1e-4, math.hypot(ax, az)))) if imu_ok else 0.0
        e1 = sum(pkt.emg1) / max(1, len(pkt.emg1))
        e2 = sum(pkt.emg2) / max(1, len(pkt.emg2))
        with self._live_lock:
            self._live["last_t"] = time.monotonic()
            self._live["fmg"] = [float(fmg[0]), float(fmg[1]), float(fmg[2]), float(fmg[3])]
            self._live["emg"] = [float(e1), float(e2)]
            self._live["imu_ok"] = imu_ok
            self._live["roll"] = roll
            self._live["pitch"] = pitch

    def _poll_status(self) -> None:
        kind = "none"
        sender = None
        hz = 0.0
        if self.hub is not None:
            try:
                with self.hub.lock:
                    st = self.hub.status()
                src = st.get("source") or {}
                kind = src.get("kind", "none")
                hz = float(st.get("rate_hz") or 0.0)
                sender = src.get("sender")
                if kind == "live":
                    if sender and hz > 0.1:
                        self.var_sensor.set(f"연결됨 ({sender} · {hz:.0f} Hz)")
                    else:
                        self.var_sensor.set("ESP32 신호 대기 중 (UDP 6100)")
                elif kind == "sim":
                    self.var_sensor.set(f"시뮬레이터 동작 중 ({hz:.0f} Hz)")
                else:
                    self.var_sensor.set("입력 중지됨")
            except Exception:
                pass

        with self._live_lock:
            lv = dict(self._live)
        alive = (time.monotonic() - float(lv["last_t"])) < 1.0 and hz > 0.1

        if kind == "sim" and alive:
            self.lbl_live_wifi.configure(text=f"● 시뮬레이터 ({hz:.0f} Hz)", bg="#dbeafe", fg="#1e40af")
        elif alive:
            self.lbl_live_wifi.configure(text=f"● Wi-Fi 연결됨 ({hz:.1f} Hz · {sender or 'ESP32'})", bg="#dcfce7", fg="#166534")
        else:
            self.lbl_live_wifi.configure(text="● ESP32 미연결 (0.0 Hz)", bg="#fee2e2", fg="#991b1b")

        if alive and lv["imu_ok"]:
            self.lbl_live_imu.configure(
                text=f"IMU OK R{lv['roll']:+.0f}° P{lv['pitch']:+.0f}°", bg="#dcfce7", fg="#166534"
            )
        else:
            self.lbl_live_imu.configure(text="IMU OFF", bg="#fee2e2", fg="#991b1b")

        for i, lb in enumerate(self.lbl_live_fsr):
            v = int(round(lv["fmg"][i])) if alive else 0
            if alive and v >= 30:
                lb.configure(text=f"F{i + 1}:{v:4d}", bg="#e0f2fe", fg="#0369a1")
            else:
                lb.configure(text=f"F{i + 1}:{v:4d}", bg="#f1f5f9", fg="#475569")
        for i, lb in enumerate(self.lbl_live_emg):
            v = int(round(lv["emg"][i])) if alive else 0
            lb.configure(text=f"E{i + 1}:{v:4d}", bg="#f1f5f9", fg="#0f172a" if alive else "#64748b")

        self.var_bridge.set(self.bridge.status_text)
        self.root.after(250, self._poll_status)

    # ───────── 사용자 액션 ─────────

    def open_dashboard(self) -> None:
        url = f"http://127.0.0.1:{self.port}/"
        webbrowser.open(url)
        self.log(f"브라우저 열기: {url}")

    def open_data_dir(self) -> None:
        try:
            os.startfile(str(self.data_dir))
        except OSError as e:
            self.log(f"폴더 열기 실패: {e}")

    def switch_source(self, kind: str) -> None:
        if self.hub is None:
            return
        r = self.hub.set_source(kind)
        if r.get("ok"):
            self.log(f"입력 소스 전환 → {kind}")
        else:
            self.log(f"입력 소스 전환 실패 ({kind}): {r.get('error')}")

    def _toggle_bridge(self) -> None:
        on = bool(self.var_bridge_en.get())
        self.bridge.set_enabled(on)
        self._save_settings()
        self.log(f"USB 자동 브리지: {'켜짐' if on else '꺼짐'}")

    def _refresh_ip(self) -> None:
        ip = detect_local_ip()
        self.var_pc_ip.set(ip)
        self.var_fallback_ip.set(ip)
        self.log(f"PC 로컬 IP 갱신: {ip}")

    def refresh_ports(self) -> None:
        self.port_items = list_serial_ports()
        labels = [str(p["label"]) for p in self.port_items]
        self.cb_com["values"] = labels
        if labels:
            self.cb_com.current(0)
        else:
            self.var_com.set("연결된 USB COM 포트 없음")

    def _selected_com_device(self) -> Optional[str]:
        idx = self.cb_com.current()
        if 0 <= idx < len(self.port_items):
            return str(self.port_items[idx]["device"])
        return None

    def _selected_sketch_name(self) -> str:
        idx = self.cb_sketch.current()
        if 0 <= idx < len(SKETCHES):
            return SKETCHES[idx][0]
        return SKETCHES[0][0]

    def save_wifi_only(self) -> None:
        self._save_settings()
        sketch_dir = resolve_sketch_dir("armband_sender")
        try:
            out = write_wifi_config_h(
                sketch_dir,
                [(self.var_ssid1.get(), self.var_pass1.get()), (self.var_ssid2.get(), self.var_pass2.get())],
                self.var_fallback_ip.get(),
            )
            self.log(f"Wi-Fi 설정 저장 완료: {out}")
            messagebox.showinfo(APP_TITLE, f"wifi_config.h 저장 완료!\n\n경로: {out}")
        except ValueError as e:
            messagebox.showwarning(APP_TITLE, str(e))

    def _set_flash_busy(self, busy: bool) -> None:
        self.busy_flash = busy
        state = "disabled" if busy else "normal"
        self.root.after(0, lambda: (
            self.btn_upload.configure(state=state),
            self.btn_save_wifi.configure(state=state),
            self.btn_serial_peek.configure(state=state),
        ))

    def install_arduino_cli(self) -> None:
        if self.busy_flash:
            return
        if not messagebox.askyesno(
            APP_TITLE,
            "Windows 패키지 관리자(winget)로 Arduino CLI를 자동 설치할까요?\n(설치 후 ESP32 업로드를 바로 사용할 수 있습니다.)",
        ):
            return
        self._set_flash_busy(True)

        def _worker() -> None:
            try:
                self.log("Arduino CLI 설치 시작 (winget)...")
                rc = run_cli_stream(
                    ["winget", "install", "--id", "ArduinoSA.CLI", "-e", "--accept-package-agreements", "--accept-source-agreements"],
                    self.log,
                )
                cli = find_arduino_cli()
                if rc == 0 and cli:
                    self.log(f"Arduino CLI 설치 완료: {cli}")
                    self.root.after(0, lambda: (self.var_cli_status.set("arduino-cli 준비됨"), self.btn_install_cli.pack_forget()))
                else:
                    self.log(f"Arduino CLI 설치 종료 (코드 {rc}). 설치 후 런처를 다시 켜거나 수동 설치해 주세요.")
            except FileNotFoundError:
                self.log("winget 을 찾을 수 없습니다. https://arduino.github.io/arduino-cli/ 에서 수동 설치해 주세요.")
            finally:
                self._set_flash_busy(False)

        threading.Thread(target=_worker, daemon=True).start()

    def start_flash_esp32(self) -> None:
        if self.busy_flash:
            return
        self._save_settings()
        sketch_name = self._selected_sketch_name()
        com_port = self._selected_com_device()
        if not com_port:
            self.refresh_ports()
            com_port = self._selected_com_device()
        if not com_port:
            messagebox.showwarning(APP_TITLE, "USB로 연결된 ESP32 COM 포트를 찾지 못했습니다.\n데이터 케이블 연결 후 [포트 새로고침]을 눌러주세요.")
            return

        cli = find_arduino_cli()
        if not cli:
            messagebox.showwarning(
                APP_TITLE,
                "arduino-cli가 설치되어 있지 않습니다.\n오른쪽 [Arduino CLI 자동 설치] 버튼을 누르거나 Arduino CLI를 설치해 주세요.",
            )
            return

        sketch_dir = resolve_sketch_dir(sketch_name)
        if sketch_name == "armband_sender":
            try:
                out = write_wifi_config_h(
                    sketch_dir,
                    [(self.var_ssid1.get(), self.var_pass1.get()), (self.var_ssid2.get(), self.var_pass2.get())],
                    self.var_fallback_ip.get(),
                )
                self.log(f"wifi_config.h 생성: {out}")
            except ValueError as e:
                messagebox.showwarning(APP_TITLE, str(e))
                return

        self._set_flash_busy(True)

        def _worker() -> None:
            self.log(f"=== ESP32 업로드 시작: {sketch_name} -> {com_port} ===")
            self.bridge.pause_for_upload()
            try:
                # 1. esp32:esp32 코어 설치 여부 확인
                chk = subprocess.run([cli, "core", "list"], **_subprocess_kwargs())
                if "esp32:esp32" not in (chk.stdout or ""):
                    self.log("esp32:esp32 보드 패키지가 없어 자동 설치합니다 (최초 1회, 1~3분 소요)...")
                    run_cli_stream([cli, "config", "init", "--overwrite"], self.log)
                    run_cli_stream([cli, "config", "add", "board_manager.additional_urls", ESP32_INDEX_URL], self.log)
                    if run_cli_stream([cli, "core", "update-index"], self.log) != 0:
                        self.log("실패: 보드 인덱스 갱신 오류 (인터넷 연결 확인)")
                        return
                    if run_cli_stream([cli, "core", "install", "esp32:esp32"], self.log) != 0:
                        self.log("실패: esp32:esp32 코어 설치 오류")
                        return

                # 2. 컴파일
                self.log(f"컴파일 중: {sketch_dir}")
                rc = run_cli_stream([cli, "compile", "--fqbn", ESP32_FQBN, str(sketch_dir)], self.log)
                if rc != 0:
                    self.log(f"컴파일 실패 (코드 {rc})")
                    self.root.after(0, lambda: messagebox.showerror(APP_TITLE, "ESP32 컴파일에 실패했습니다. 아래 로그를 확인해 주세요."))
                    return

                # 3. 업로드
                self.log(f"업로드 중 ({com_port})... 필요 시 ESP32 BOOT 버튼을 1초간 누르세요.")
                rc = run_cli_stream([cli, "upload", "-p", com_port, "--fqbn", ESP32_FQBN, str(sketch_dir)], self.log)
                if rc != 0:
                    self.log(f"업로드 실패 (코드 {rc})")
                    self.root.after(0, lambda: messagebox.showerror(APP_TITLE, f"{com_port} 업로드에 실패했습니다.\n(BOOT 버튼 또는 케이블 확인)"))
                    return

                self.log(f"=== 업로드 완료! ({sketch_name} -> {com_port}) ===")
                self.root.after(0, lambda: messagebox.showinfo(APP_TITLE, f"ESP32 업로드 완료!\n({sketch_name} → {com_port})"))
            finally:
                self.bridge.resume_after_upload()
                self._set_flash_busy(False)

        threading.Thread(target=_worker, daemon=True, name="esp32-flash").start()

    def peek_serial_output(self) -> None:
        if self.busy_flash or serial is None:
            return
        com_port = self._selected_com_device()
        if not com_port:
            messagebox.showwarning(APP_TITLE, "먼저 ESP32 USB 포트를 선택해 주세요.")
            return
        self._set_flash_busy(True)

        def _worker() -> None:
            self.bridge.pause_for_upload()
            self.log(f"--- 시리얼 모니터 5초 확인 ({com_port}, 115200 baud) ---")
            try:
                ser = serial.Serial()
                ser.port, ser.baudrate, ser.timeout = com_port, 115200, 0.2
                ser.dtr = False
                ser.rts = False
                ser.open()
                t_end = time.monotonic() + 5.0
                got_any = False
                with ser:
                    while time.monotonic() < t_end:
                        raw = ser.readline()
                        if raw:
                            got_any = True
                            if E2_HEADER in raw:
                                self.log("  [USB 바이너리 E2 패킷 스트리밍 감지됨]")
                            else:
                                txt = raw.decode("utf-8", errors="replace").strip()
                                if txt:
                                    self.log(f"  {txt}")
                if not got_any:
                    self.log("  (5초간 출력 없음 — 보드 EN/RST 리셋 버튼을 눌러 확인해 보세요)")
            except Exception as e:
                self.log(f"시리얼 열기 실패: {e}")
            finally:
                self.log("--- 시리얼 확인 종료 ---")
                self.bridge.resume_after_upload()
                self._set_flash_busy(False)

        threading.Thread(target=_worker, daemon=True, name="serial-peek").start()

    def _on_close(self) -> None:
        self._save_settings()
        self.bridge.stop()
        if self.hub is not None:
            try:
                self.hub.stop_source()
            except Exception:
                pass
        if self.srv is not None:
            try:
                self.srv.shutdown()
                self.srv.server_close()
            except Exception:
                pass
        self.root.destroy()
        os._exit(0)


def run_self_test(out_path: Optional[str] = None) -> int:
    """EXE 번들 무결성 자가 점검 (웹 대시보드·허브·ML 엔진·ESP32 스케치)."""
    import tempfile
    import traceback
    import urllib.request

    try:
        from app.engine import presets
        from app.engine.model import WrenchClassifier
        from app.hub.server import WEB

        assert WEB.is_dir() and (WEB / "index.html").is_file(), f"대시보드 누락: {WEB}"
        for name, _ in SKETCHES:
            sk = bundle_root() / sketch_rel_dir(name) / f"{name}.ino"
            assert sk.is_file(), f"스케치 누락: {sk}"

        with tempfile.TemporaryDirectory(prefix="sh_selftest_") as td:
            td_path = Path(td)
            ensure_data_dir(td_path / "data")
            h_path = write_wifi_config_h(td_path / "sketch", [("TestWiFi", "pass1234")], "192.168.0.10")
            assert "TestWiFi" in h_path.read_text(encoding="utf-8")

            hub = Hub(td_path / "data", udp=False)
            r = hub.set_source("sim", seed=1)
            assert r.get("ok"), f"시뮬 시작 실패: {r}"
            srv = serve(hub, host="127.0.0.1", port=0)
            port = srv.server_address[1]
            t = threading.Thread(target=srv.serve_forever, daemon=True)
            t.start()
            try:
                time.sleep(0.4)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/", timeout=5) as resp:
                    assert resp.status == 200
                    html = resp.read().decode("utf-8")
                    assert "Synchronizing Hands" in html
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state", timeout=5) as resp:
                    assert resp.status == 200
                    state = json.loads(resp.read().decode("utf-8"))
                    assert "sim_enabled" in state and "infer" in state and "preset" in state
            finally:
                hub.stop_source()
                srv.shutdown()
                srv.server_close()

            # sklearn + scipy 번들 점검
            from scipy.signal import butter, filtfilt
            from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
            _ = (butter, filtfilt, LinearDiscriminantAnalysis, presets.get("demo7"), WrenchClassifier)

        msg = "SELF_TEST_OK\n"
        if out_path:
            Path(out_path).write_text(msg, encoding="utf-8")
        if sys.stdout is not None:
            print("SELF_TEST_OK")
        return 0
    except Exception:
        err = traceback.format_exc()
        if out_path:
            Path(out_path).write_text(err, encoding="utf-8")
        if sys.stderr is not None:
            print(err, file=sys.stderr)
        return 1


def main() -> None:
    ap = argparse.ArgumentParser(description="Synchronizing Hands 원클릭 GUI 런처")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--source", default="live", choices=("live", "sim", "none"))
    ap.add_argument("--no-browser", action="store_true", help="시작 시 브라우저 자동 열기 끄기")
    ap.add_argument("--self-test", action="store_true", help="번들·서버·엔진 자가 점검 후 종료")
    ap.add_argument("--self-test-out", default=None, help="자가 점검 결과 기록 파일 경로")
    args = ap.parse_args()

    if args.self_test:
        raise SystemExit(run_self_test(args.self_test_out))

    root = tk.Tk()
    LauncherApp(root, port=args.port, auto_open=not args.no_browser, start_source=args.source)
    root.mainloop()


if __name__ == "__main__":
    main()
