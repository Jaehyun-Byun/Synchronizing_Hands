"""허브: 패킷 한 줄기를 받아 판단 엔진·녹화·보정·학습·보조자 화면·웹 화면에 나눠 준다.

웹 화면은 이 허브가 보내는 이벤트(SSE)만 그린다. 숫자는 전부 Python 엔진이 계산한 값이다.
data/ 폴더 구조
  calib/<이름>.json         보정값
  sessions/<시각>_<이름>.jsonl  원시 패킷 녹화 (라벨 포함)
  models/<이름>.pkl (+ .json 리포트)
  reports/                  sim/check.py 결과
  active.json               지금 쓰는 프리셋·보정·모델·조정값
"""

from __future__ import annotations

import json
import queue
import threading
import time
from dataclasses import asdict, replace
from pathlib import Path
from typing import Callable, Dict, List, Optional

from ..engine import presets
from ..engine.calibration import CalibrationProfile, calibration_from_packets, load_calibration, save_calibration
from ..engine.model import WrenchClassifier
from ..engine.recognizer import WrenchRecognizer
from ..link.recording import PacketRecorder
from .sources import DisplayLink, ReplaySource, SimSource, UdpSource, start_finder

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SHOW_FEATS = (
    "fsr_max", "n_tip", "fmg_mean", "fmg_max", "fmg1", "fmg2", "fmg3", "fmg4",
    "emg1_rms", "emg2_rms", "emg_ratio", "emg_cci", "emg_diff",
    "grav_x", "grav_y", "grav_z", "short_gyro_rms",
    "theta_deg", "theta_grip", "r_uni", "gyro_rms", "gyro_dom_rms",
    "zc_omega", "e_rot", "lever_cm", "lever_fit", "lin_acc_rms", "acc_dyn_rms", "grip_frac",
)
TUNABLE = {
    "gate": ("enabled", "min_fsr_max", "min_fmg_mean", "min_emg_rms", "min_theta_deg", "min_uniaxiality",
             "min_gyro_dom_rms_dps", "min_lever_cm", "lever_trust_fit", "min_theta_grip_deg", "min_reversals"),
    "hysteresis": ("ema_alpha", "enter_prob", "enter_frames", "exit_prob", "exit_frames", "fast_release_frames"),
}
DIAG_KO = {"hpf": "EMG 20 Hz 고역 필터", "notch": "60 Hz 노치", "gate": "물리 문턱", "hyst": "켜기·끄기 안정화"}
SOURCE_KO = {"live": "실제 Pico 녹화", "sim": "시뮬레이터 녹화", "mixed": "녹화 (실기기 + 시뮬)"}
REASON_KO = {
    "PASS": "통과", "GATE_OFF": "문턱 꺼짐",
    "REJECT_IDLE": "안 쥐고 안 돌림", "REJECT_NO_GRIP": "빈손 움직임", "REJECT_STATIC": "회전 부족",
    "REJECT_NON_UNIAXIAL": "여러 축으로 흔들림", "REJECT_SPIN_IN_PLACE": "제자리 비틀기(반경 작음)",
    "REJECT_NOT_TURNED_WHILE_GRIPPING": "쥔 채로 안 돌림", "REJECT_SINGLE_SWING": "한 번 휙 (왕복 없음)",
}


def reason_ko(reason: str) -> str:
    key = reason.split(" ")[0]
    return REASON_KO.get(key, reason)


class Bus:
    """웹 화면으로 보내는 이벤트 방송 (구독자마다 큐 하나)."""

    def __init__(self) -> None:
        self._subs: List[queue.Queue] = []
        self._lock = threading.Lock()

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=400)
        with self._lock:
            self._subs.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def publish(self, event: str, data) -> None:
        msg = f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, separators=(',', ':'))}\n\n"
        with self._lock:
            for q in list(self._subs):
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    pass


def _safe_name(name: str, default: str) -> str:
    keep = "".join(ch for ch in (name or "") if ch.isalnum() or ch in "-_")     # 한글도 isalnum() 이 참
    return keep[:40] or default


class Hub:
    def __init__(self, data_dir: Path = DATA, udp: bool = True, trigger_mode: str = "wrench") -> None:
        self.data = Path(data_dir)
        self.udp = udp                             # False: UDP 6002·6100·6101 을 열지 않는다 (시험용 --no-udp)
        self.trigger_mode = trigger_mode           # "wrench" (기본) | "index" (검지 GP28 누름 → 보조자 LED 직결)
        self._index_pressed = False
        self.diag = {k: True for k in DIAG_KO}     # 대시보드 진단 스위치. 저장하지 않는다 (허브를 다시 켜면 모두 켜짐)
        for sub in ("calib", "sessions", "models", "reports"):
            (self.data / sub).mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.bus = Bus()
        self.active = self._load_active()
        self.preset = presets.get(self.active.get("preset", presets.DEFAULT_PRESET))
        self.cfg = self.preset.config
        self.calib = CalibrationProfile()
        self.clf: Optional[WrenchClassifier] = None
        self.notice = ""
        self._restore()
        self.recognizer = WrenchRecognizer(self.calib, self.clf, self.cfg)

        self.source = None
        self._src_thread: Optional[threading.Thread] = None
        self._src_stop = threading.Event()
        self.display = DisplayLink(self.cfg.network.result_port, enabled=udp)
        self.finder_error = start_finder(self.cfg.network.find_port) if udp else "UDP 꺼짐 (--no-udp)"
        self.taps: List[Callable] = []     # 패킷마다 (패킷, 판단 프레임 또는 None, 입력 종류) 를 받는 곳: 대시보드 연결부
        self._tap_error = ""
        self._hold = (0.0, 0)              # 보조자 화면 시험: (끝나는 시각, 보낼 상태)

        self.rec: Optional[dict] = None
        self.cal: Optional[dict] = None
        self.train_state: dict = {"running": False}
        self.n_packets = 0
        self.n_frames = 0
        self.last_wall = 0.0
        self.stale = True
        self.last_frame: Optional[dict] = None
        self.state = 0
        self.prob_pct = 0
        self._last_wr = 0.0                # 보조자 Pico 로 마지막 결과를 보낸 시각
        self._len_cache: Dict[str, tuple] = {}   # 녹화 파일 → (수정 시각, 초)
        self._rate_mark = (time.time(), 0)
        self.rate_hz = 0.0
        threading.Thread(target=self._watchdog, daemon=True).start()

    # ───────── 저장된 상태 ─────────

    def _load_active(self) -> dict:
        p = self.data / "active.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except ValueError:
                pass
        return {"preset": presets.DEFAULT_PRESET, "calib": None, "model": None, "overrides": {}}

    def _save_active(self) -> None:
        (self.data / "active.json").write_text(json.dumps(self.active, ensure_ascii=False, indent=1), encoding="utf-8")

    def _apply_overrides(self) -> None:
        cfg = self.preset.config
        for section, kv in (self.active.get("overrides") or {}).items():
            if section in TUNABLE and kv:
                sec = getattr(cfg, section)
                ok = {k: type(getattr(sec, k))(v) for k, v in kv.items() if k in TUNABLE[section]}
                cfg = replace(cfg, **{section: replace(sec, **ok)})
        d = self.diag
        if not d["gate"]:
            cfg = replace(cfg, gate=replace(cfg.gate, enabled=False))
        if not d["hyst"]:
            cfg = replace(cfg, hysteresis=replace(cfg.hysteresis, enter_prob=0.55, enter_frames=1, exit_prob=0.55,
                                                  exit_frames=1, ema_alpha=1.0))
        if not d["hpf"]:
            cfg = replace(cfg, emg_filter=replace(cfg.emg_filter, highpass_hz=0.5))
        if not d["notch"]:
            cfg = replace(cfg, emg_filter=replace(cfg.emg_filter, notch_q=1000.0))
        self.cfg = cfg

    def _restore(self) -> None:
        self._apply_overrides()
        name = self.active.get("calib")
        if name and (self.data / "calib" / f"{name}.json").exists():
            self.calib = load_calibration(self.data / "calib" / f"{name}.json")
        elif name:
            self.notice = f"보정 파일 {name} 이 없어 기본값을 씁니다"
            self.active["calib"] = None
        name = self.active.get("model")
        if name and (self.data / "models" / f"{name}.pkl").exists():
            try:
                clf = WrenchClassifier.load(self.data / "models" / f"{name}.pkl")
                if tuple(clf.feature_names) == tuple(self.preset.features):
                    self.clf = clf
                else:
                    self.notice = f"모델 {name} 의 특징 목록이 프리셋 {self.preset.name} 과 달라 쓰지 않습니다"
            except Exception as e:  # 손상된 파일
                self.notice = f"모델 {name} 을 읽지 못했습니다: {e}"
        elif name:
            self.active["model"] = None

    def _rebuild(self) -> None:
        self.recognizer = WrenchRecognizer(self.calib, self.clf, self.cfg)
        self.state, self.prob_pct = 0, 0

    # ───────── 입력 ─────────

    def set_source(self, kind: str, **kw) -> dict:
        self.stop_source()
        try:
            if kind == "sim":
                src = SimSource(seed=int(kw.get("seed", 1)), network=kw.get("network", "normal"),
                                finger_set=kw.get("fingers", "TIMP"))
            elif kind == "live":
                if not self.udp:
                    return {"ok": False, "error": "UDP 를 끈 허브입니다 (--no-udp 없이 다시 켜세요)"}
                src = UdpSource(self.cfg.network.sensor_port)
            elif kind == "replay":
                path = self.data / "sessions" / Path(kw["file"]).name
                src = ReplaySource(path, speed=float(kw.get("speed", 1.0)))
            elif kind == "none":
                self._publish_status()
                return {"ok": True}
            else:
                return {"ok": False, "error": f"모르는 입력 {kind}"}
        except OSError as e:
            return {"ok": False, "error": f"UDP {self.cfg.network.sensor_port} 를 열 수 없습니다 (허브가 이미 켜져 있으면 그 창을 닫으세요): {e}"}
        except (KeyError, FileNotFoundError) as e:
            return {"ok": False, "error": f"파일 없음: {e}"}
        with self.lock:
            self.source = src
            self._calib_for_source(src)
            self._rebuild()
            self.stale = True
        self._src_stop = threading.Event()
        self._src_thread = threading.Thread(target=self._run_source, args=(src, self._src_stop), daemon=True)
        self._src_thread.start()
        self._publish_status()
        return {"ok": True}

    def _calib_for_source(self, src) -> None:
        """녹화를 재생할 때는 녹화 당시 보정을 쓴다 (보정이 다르면 같은 손 힘도 다른 값이 된다).
        다른 입력으로 돌아오면 지금 쓰는 보정(active.json)으로 되돌린다."""
        self.notice = ""
        name = self.active.get("calib")
        if isinstance(src, ReplaySource):
            rec_cal = (src.rep.header or {}).get("calib")
            if rec_cal and (self.data / "calib" / f"{rec_cal}.json").exists():
                name = rec_cal
                if rec_cal != self.active.get("calib"):
                    self.notice = f"재생 중: 녹화 당시 보정 {rec_cal} 을 씁니다 (지금 보정은 그대로)"
            elif rec_cal:
                self.notice = f"녹화 당시 보정 {rec_cal} 이 없어 지금 보정으로 재생합니다 (값이 어긋날 수 있음)"
        path = self.data / "calib" / f"{name}.json" if name else None
        self.calib = load_calibration(path) if path and path.exists() else CalibrationProfile()

    def _run_source(self, src, stop: threading.Event) -> None:
        try:
            src.run(self.on_packet, stop)
        except Exception as e:  # 시뮬레이터 오류 등은 화면에 알린다
            self.bus.publish("toast", {"msg": f"입력 중단: {e}"})

    def stop_source(self) -> None:
        if self._src_thread is not None:
            self._src_stop.set()
            self._src_thread.join(timeout=2.0)
        self._src_thread = None
        self.source = None

    def on_packet(self, pkt, truth=None, tag: str = "", label=None) -> None:
        with self.lock:
            self.last_wall = time.time()
            if self.stale:
                self.stale = False
            self.n_packets += 1
            if self.rec is not None:
                self._record(pkt, truth)
            if self.cal is not None:
                self._cal_feed(pkt, tag)
            fr = self.recognizer.step_packet(pkt.emg1, pkt.emg2, pkt.slow_frames, seq=pkt.seq)
            if self.trigger_mode == "index":
                # 검지(tip[1]) 압력 직결 모드: 누름 >= 150 ON, 뗌 < 80 OFF (0~1023 기준, 보정 전에도 즉시 동작)
                idx_raw = max(float(s["tip"][1]) for s in pkt.slow_frames)
                prev_on = self._index_pressed
                self._index_pressed = idx_raw >= (80.0 if prev_on else 150.0)
                if fr is not None:
                    idx_prob = min(1.0, max(0.0, idx_raw / 400.0))
                    new_st = 1 if self._index_pressed else 0
                    fr = replace(
                        fr,
                        raw_prob=1.0 if new_st else idx_prob,
                        top_class="WRENCH" if new_st else "IDLE",
                        hysteresis=replace(
                            fr.hysteresis,
                            state=new_st,
                            smooth_prob=1.0 if new_st else idx_prob,
                            transition=("ENTER_WRENCH" if new_st and not prev_on else ("EXIT_WRENCH" if prev_on and not new_st else "HOLD")),
                        ),
                    )
                elif self._index_pressed != prev_on:
                    # 1.5초 창 워밍업 중에도 검지를 누르면 보조자 LED 가 바로 반응하게
                    self.state = 1 if self._index_pressed else 0
                    self.prob_pct = min(100, int(round(idx_raw / 4.0)))
                    if self.last_wall >= self._hold[0]:
                        self.display.send(self.state, self.prob_pct)
                        self._last_wr = self.last_wall
            if self.taps:
                kind = self.source.kind if self.source is not None else "none"
                for tap in self.taps:
                    try:
                        tap(pkt, fr, kind)
                    except Exception as e:   # 연결부 오류가 판단·녹화·보조자 화면을 멈추지 않게
                        if str(e) != self._tap_error:
                            self._tap_error = str(e)
                            self.bus.publish("toast", {"msg": f"대시보드 연결부 오류: {e}"})
            ext = self.recognizer.extractor
            if self.n_packets % 2 == 0:
                lv = ext.latest_levels()
                lv["t"] = int(self.last_wall * 1000)
                lv["truth"] = bool(getattr(truth, "wrench", False)) if truth is not None and not isinstance(truth, str) else None
                self.bus.publish("sig", lv)
            if fr is None:
                return
            self.n_frames += 1
            self.state = fr.state
            self.prob_pct = fr.prob_pct
            if self.last_wall < self._hold[0]:
                self.display.send(self._hold[1], 100 if self._hold[1] else 0)
            else:
                self.display.send(fr.state, fr.prob_pct)
            self._last_wr = self.last_wall
            tr = None
            if truth is not None:
                from ..sim.actions import ACTIONS
                act = truth if isinstance(truth, str) else truth.action
                tr = {"action": act, "ko": ACTIONS[act].name_ko if act in ACTIONS else act,
                      "wrench": bool(getattr(truth, "wrench", ACTIONS[act].is_wrench if act in ACTIONS else False))}
            f = fr.features
            self.last_frame = {
                "t": int(self.last_wall * 1000), "state": fr.state,
                "p": round(fr.raw_prob, 3), "ps": round(fr.hysteresis.smooth_prob, 3),
                "top": fr.top_class, "probs": {k: round(v, 3) for k, v in fr.probs.items()},
                "gate": fr.gate.passed, "reason": fr.gate.reason, "reason_ko": reason_ko(fr.gate.reason),
                "grip_ok": fr.gate.grip_ok, "motion_ok": fr.gate.motion_ok,
                "f": {k: round(float(f[k]), 3) for k in SHOW_FEATS if k in f},
                "transition": fr.hysteresis.transition, "truth": tr, "ms": round(fr.infer_ms, 2),
                "net": {"missing": ext.missing_packets, "filled": ext.filled_packets, "resets": ext.window_resets},
            }
            self.bus.publish("frame", self.last_frame)

    def _watchdog(self) -> None:
        """센서 패킷이 끊기면 화면을 '신호 끊김'으로. 1초마다 상태 방송."""
        last_status = 0.0
        while True:
            time.sleep(0.1)
            now = time.time()
            with self.lock:
                if self.source is not None and not self.stale and now - self.last_wall > self.cfg.network.stale_ms / 1000.0:
                    self.stale = True
                    self.recognizer.fsm.reset()
                    self.state, self.prob_pct = 0, 0
                    self.bus.publish("toast", {"msg": "센서 신호 끊김 — 보조자 화면을 회색으로 바꿉니다"})
                if now < self._hold[0]:
                    if int(now * 10) % 2 == 0:
                        self.display.send(self._hold[1], 100 if self._hold[1] else 0)
                elif self.stale and int(now * 10) % 5 == 0:
                    self.display.send(0, 0, DisplayLink.FLAG_STALE)
                elif not self.stale and now - self._last_wr > 0.5:
                    # 패킷은 오는데 판단이 잠시 없을 때 (끊긴 뒤 1.5초 창을 다시 채우는 중) 직전 상태를 계속 알려
                    # 보조자 Pico 의 자체 감시(1.5초)가 '연결 끊김'으로 착각하지 않게 한다
                    self.display.send(self.state, self.prob_pct)
                    self._last_wr = now
                if self.cal is not None and self.cal.get("mode") == "live":
                    self._cal_tick(now)
            if now - last_status >= 1.0:
                last_status = now
                self._publish_status()

    # ───────── 상태 ─────────

    def status(self) -> dict:
        now = time.time()
        t0, n0 = self._rate_mark
        if now - t0 >= 1.0:
            self.rate_hz = (self.n_packets - n0) / (now - t0)
            self._rate_mark = (now, self.n_packets)
        ext = self.recognizer.extractor
        return {
            "source": self.source.info() if self.source is not None else {"kind": "none"},
            "stale": self.stale, "rate_hz": round(self.rate_hz, 1), "packets": self.n_packets,
            "ready": ext.ready, "fill": round(ext.fill_ratio, 2),
            "preset": self.preset.name, "preset_summary": self.preset.summary,
            "calib": self.active.get("calib"), "model": self.active.get("model"),
            "model_preset": self.clf.preset if self.clf else None,
            "physics_only": self.clf is None,
            "display": self.display.info(), "finder_error": self.finder_error,
            "recording": self._rec_info(), "calibrating": self.cal.get("phase") if self.cal else None,
            "training": {k: v for k, v in self.train_state.items() if k != "report"},
            "notice": self._notice(), "diag": dict(self.diag), "state": self.state, "prob_pct": self.prob_pct,
        }

    def _notice(self) -> str:
        off = [DIAG_KO[k] for k, on in self.diag.items() if not on]
        if not off:
            return self.notice
        return (self.notice + " · " if self.notice else "") + "대시보드에서 끔(진단용): " + ", ".join(off)

    def _publish_status(self) -> None:
        with self.lock:
            st = self.status()
        self.bus.publish("status", st)

    # ───────── 시뮬레이터 조작 ─────────

    def sim_action(self, action: str, dur: float, now: bool = True) -> dict:
        src = self.source
        if not isinstance(src, SimSource):
            return {"ok": False, "error": "시뮬레이터 입력일 때만 됩니다"}
        from ..sim.actions import ACTIONS
        if action not in ACTIONS:
            return {"ok": False, "error": f"모르는 동작 {action}"}
        if now:
            src.clear_requests()
        src.request(action, max(1.0, min(60.0, float(dur))), cut=bool(now))
        return {"ok": True, "queue": src.queued()}

    def sim_auto(self, on: bool) -> dict:
        if isinstance(self.source, SimSource):
            self.source.world.auto = bool(on)
            return {"ok": True}
        return {"ok": False, "error": "시뮬레이터 입력일 때만 됩니다"}

    def sim_network(self, name: str) -> dict:
        if isinstance(self.source, SimSource):
            self.source.set_network(name)
            return {"ok": True}
        return {"ok": False, "error": "시뮬레이터 입력일 때만 됩니다"}

    # ───────── 보정 ─────────

    def calibrate(self, name: str) -> dict:
        if self.source is None:
            return {"ok": False, "error": "입력(시뮬/실기기)을 먼저 켜세요"}
        if isinstance(self.source, ReplaySource):
            return {"ok": False, "error": "녹화 재생 중에는 보정할 수 없습니다"}
        name = _safe_name(name, time.strftime("calib_%m%d_%H%M"))
        with self.lock:
            if isinstance(self.source, SimSource):
                self.source.clear_requests()
                self.cal = {"name": name, "mode": "sim", "phase": "wait", "rest": [], "grip": []}
                self.source.request("idle_rest", 3.0, tag="cal_rest", front=True)
                self.source.request("calib_grip", 3.6, tag="cal_grip", cut=True)   # 지금 동작을 끊고 바로 시작
            else:
                self.cal = {"name": name, "mode": "live", "phase": "rest", "t0": time.time(), "rest": [], "grip": []}
        self.bus.publish("calib", {"phase": self.cal["phase"], "progress": 0.0,
                                   "msg": "시뮬 사람이 손을 내려놓습니다" if self.cal["mode"] == "sim" else "3초 동안 손을 책상에 두고 힘을 완전히 빼세요"})
        return {"ok": True, "name": name}

    def _cal_feed(self, pkt, tag: str) -> None:
        c = self.cal
        if c["mode"] == "sim":
            if tag == "cal_rest":
                c["rest"].append(pkt)
                if c["phase"] != "rest":
                    c["phase"] = "rest"
                    self.bus.publish("calib", {"phase": "rest", "progress": 0.0, "msg": "힘 빼기 (3초)"})
            elif tag == "cal_grip":
                c["grip"].append(pkt)
                if c["phase"] != "grip":
                    c["phase"] = "grip"
                    self.bus.publish("calib", {"phase": "grip", "progress": 0.45, "msg": "꽉 쥐기 (3.6초)"})
            elif c["grip"]:
                self._cal_finish(c["rest"][-100:], c["grip"][25:175])
        else:
            (c["rest"] if c["phase"] == "rest" else c["grip"]).append(pkt)

    def _cal_tick(self, now: float) -> None:
        c = self.cal
        el = now - c["t0"]
        if c["phase"] == "rest" and el >= 3.0:
            c["phase"] = "grip"
            self.bus.publish("calib", {"phase": "grip", "progress": 0.45, "msg": "모든 손끝에 힘을 주어 꽉 쥐세요 (3초)"})
        elif c["phase"] == "grip" and el >= 6.6:
            self._cal_finish(c["rest"][-100:], c["grip"][25:175])
        elif int(el * 5) != c.get("_tick"):
            c["_tick"] = int(el * 5)
            self.bus.publish("calib", {"phase": c["phase"], "progress": min(1.0, el / 6.6)})

    def _cal_finish(self, rest, grip) -> None:
        name = self.cal["name"]
        self.cal = None
        if len(rest) < 50 or len(grip) < 80:
            self.bus.publish("calib", {"phase": "error", "msg": f"패킷이 부족합니다 (쉼 {len(rest)}, 쥠 {len(grip)}). 다시 해 주세요"})
            return
        prof = calibration_from_packets(rest, grip, self.cfg)
        save_calibration(self.data / "calib" / f"{name}.json", prof)
        self.calib = prof
        self.active["calib"] = name
        self._save_active()
        self._rebuild()
        self.bus.publish("calib", {"phase": "done", "progress": 1.0, "name": name, "profile": prof.to_dict(),
                                   "msg": f"보정 저장: data/calib/{name}.json"})
        self.bus.publish("files", {})

    # ───────── 녹화 ─────────

    def record_start(self, name: str, auto_label: bool = False) -> dict:
        if self.source is None:
            return {"ok": False, "error": "입력을 먼저 켜세요"}
        with self.lock:
            if self.rec is not None:
                return {"ok": False, "error": "이미 녹화 중입니다"}
            stem = time.strftime("%Y%m%d_%H%M%S") + "_" + _safe_name(name, "rec")
            path = self.data / "sessions" / f"{stem}.jsonl"
            src = self.source.info()
            header = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "source": src.get("kind"),
                      "calib": self.active.get("calib"), "preset": self.preset.name,
                      "sim_seed": src.get("seed"), "auto_label": bool(auto_label and isinstance(self.source, SimSource))}
            self.rec = {"path": path, "writer": PacketRecorder(path, header=header), "label": None, "sub": None,
                        "block": 0, "auto": header["auto_label"], "counts": {}, "n": 0, "t0": time.time(), "last_key": None}
        self._publish_status()
        return {"ok": True, "file": path.name}

    def record_label(self, label: Optional[str], sub: Optional[str] = None) -> dict:
        with self.lock:
            if self.rec is None:
                return {"ok": False, "error": "녹화 중이 아닙니다"}
            r = self.rec
            label = label or None
            if (label, sub) != (r["label"], r["sub"]) and label is not None:
                r["block"] += 1
            r["label"], r["sub"] = label, (sub or label)
        self._publish_status()
        return {"ok": True}

    def _record(self, pkt, truth) -> None:
        r = self.rec
        act = None if truth is None else (truth if isinstance(truth, str) else truth.action)
        lab, sub = r["label"], r["sub"]
        if r["auto"] and truth is not None and not isinstance(truth, str):
            lab, sub = (truth.label or None), (truth.sub or None)
            key = (lab, act)
            if key != r["last_key"]:
                r["last_key"] = key
                if lab:
                    r["block"] += 1
        r["writer"].write(pkt, label=lab, sublabel=sub, block_id=r["block"] if lab else 0, truth=act)
        r["n"] += 1
        if lab:
            r["counts"][lab] = r["counts"].get(lab, 0) + 1

    def _rec_info(self) -> Optional[dict]:
        r = self.rec
        if r is None:
            return None
        return {"file": r["path"].name, "label": r["label"], "sub": r["sub"], "block": r["block"], "auto": r["auto"],
                "seconds": round(r["n"] * 0.02, 1), "label_s": {k: round(v * 0.02, 1) for k, v in r["counts"].items()}}

    def record_stop(self) -> dict:
        with self.lock:
            r = self.rec
            if r is None:
                return {"ok": False, "error": "녹화 중이 아닙니다"}
            info = self._rec_info()
            r["writer"].close()
            self.rec = None
        self._publish_status()
        self.bus.publish("files", {})
        return {"ok": True, **info}

    # ───────── 학습 ─────────

    def train(self, sessions: List[str], name: str, preset_name: str, activate: bool = True) -> dict:
        if self.train_state.get("running"):
            return {"ok": False, "error": "이미 학습 중입니다"}
        files = [self.data / "sessions" / Path(s).name for s in sessions]
        missing = [f.name for f in files if not f.exists()]
        if not files or missing:
            return {"ok": False, "error": "녹화 파일을 고르세요" if not files else f"없는 파일: {missing}"}
        name = _safe_name(name, time.strftime("model_%m%d_%H%M"))
        preset = presets.get(preset_name or self.preset.name)
        self.train_state = {"running": True, "stage": "준비", "progress": 0.0, "name": name}
        threading.Thread(target=self._train_job, args=(files, name, preset, activate), daemon=True).start()
        return {"ok": True, "name": name}

    def _train_progress(self, stage: str, progress: float, **extra) -> None:
        self.train_state.update({"stage": stage, "progress": round(progress, 3), **extra})
        self.bus.publish("train", {k: v for k, v in self.train_state.items()})

    def _train_job(self, files: List[Path], name: str, preset, activate: bool) -> None:
        from ..engine.dataset import Dataset, build_dataset, records_from_jsonl
        try:
            total = Dataset()
            calibs, kinds = [], set()
            for k, f in enumerate(files):
                self._train_progress(f"특징 계산 {k + 1}/{len(files)}: {f.name}", k / len(files) * 0.8)
                header, recs = records_from_jsonl(f)
                kinds.add(header.get("source") or "?")
                cname = header.get("calib")
                cpath = self.data / "calib" / f"{cname}.json"
                calib = load_calibration(cpath) if cname and cpath.exists() else self.calib
                calibs.append(cname or "(현재 보정)")
                ds = build_dataset(recs, calib, preset,
                                   progress=lambda x, k=k: self._train_progress(
                                       f"특징 계산 {k + 1}/{len(files)}: {f.name}", (k + x) / len(files) * 0.8))
                total.extend(ds, block_offset=(k + 1) * 100000)
            counts = total.counts()
            need_wrench = "WRENCH" in preset.classes
            if need_wrench and ("WRENCH" not in counts or len(counts) < 2):
                raise ValueError(f"라벨이 부족합니다: {counts} (WRENCH 와 다른 동작이 모두 있어야 합니다)")
            if not need_wrench and len(counts) < 2:
                raise ValueError(f"최소 2가지 이상의 동작을 녹화해야 합니다 (현재: {counts})")
            self._train_progress("학습·검증 (Random Forest)", 0.85)
            clf = WrenchClassifier(preset.config.model, feature_names=preset.features, preset=preset.name)
            rep = clf.fit_and_evaluate(total.X, total.y, total.blocks, sublabels=total.subs,
                                       infer_hz=preset.config.sampling.infer_hz)
            from .dashboard_view import scatter_points
            source = "live" if kinds == {"live"} else ("sim" if kinds == {"sim"} else "mixed")
            clf.meta = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "sessions": [f.name for f in files],
                        "calibs": calibs, "counts": counts, "preset": preset.name,
                        "source": source, "source_ko": SOURCE_KO[source],
                        "scatter_points": scatter_points(total.X, total.y, preset.features)}
            path = self.data / "models" / f"{name}.pkl"
            clf.save(path)
            report = {**clf.meta, "report": rep.to_dict() if rep else None,
                      "importances": clf.importances[:12], "summary": rep.format_summary() if rep else ""}
            (self.data / "models" / f"{name}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
            if activate:
                self.activate(model=name)
            self.train_state = {"running": False, "stage": "완료", "progress": 1.0, "name": name, "report": report}
            self.bus.publish("train", self.train_state)
            self.bus.publish("files", {})
        except Exception as e:
            self.train_state = {"running": False, "stage": "오류", "progress": 0.0, "error": str(e)}
            self.bus.publish("train", self.train_state)

    # ───────── 시뮬 한 번에 준비 (보정 + 학습 녹화 + 학습) ─────────

    def sim_bootstrap(self) -> dict:
        if not isinstance(self.source, SimSource):
            return {"ok": False, "error": "시뮬레이터 입력일 때만 됩니다"}
        if self.train_state.get("running"):
            return {"ok": False, "error": "이미 학습 중입니다"}
        src = self.source
        self.train_state = {"running": True, "stage": "시뮬 녹화 만들기", "progress": 0.0}
        threading.Thread(target=self._sim_train_job, args=(src.seed, src.person, True), daemon=True).start()
        return {"ok": True}

    def train_bench(self, preset_name: str = "", tag: str = "") -> dict:
        """대시보드 '합성 벤치마크 학습': 새 시뮬 사람의 학습 녹화를 만들어 학습만 한다.
        지금 쓰는 보정·모델은 바꾸지 않는다 (만든 모델은 목록에 추가되고, 쓰려면 따로 고른다)."""
        if self.train_state.get("running"):
            return {"ok": False, "error": "이미 학습 중입니다"}
        import numpy as np
        from ..sim.world import sample_person
        seed = 100 + int(time.time()) % 900
        person = sample_person(np.random.default_rng(seed), "시뮬 숙련자")   # 시뮬 입력 seed 번 사람과 같은 사람
        self.train_state = {"running": True, "stage": "시뮬 녹화 만들기", "progress": 0.0}
        threading.Thread(target=self._sim_train_job, args=(seed, person, False, preset_name, tag), daemon=True).start()
        return {"ok": True, "seed": seed}

    def _sim_train_job(self, seed: int, person, use_now: bool, preset_name: str = "", tag: str = "") -> None:
        """시뮬 사람 보정 → 약 10분 학습 녹화 (키 늦게 누르기 포함) → 학습.
        use_now=True ('시뮬 한 번에 준비'): 그 보정과 모델을 바로 쓴다.  False (벤치): 파일만 만든다."""
        import numpy as np
        from ..sim.scenarios import Network, calibration, render, training_script
        try:
            rng = np.random.default_rng(seed + 99)
            preset = presets.get(preset_name or self.preset.name)
            self._train_progress("보정 (시뮬 사람 2초 쉼 + 3초 쥠)", 0.02)
            rest, grip = calibration(person, rng)
            cname = f"sim{seed}"
            prof = calibration_from_packets(rest, grip, self.cfg)
            save_calibration(self.data / "calib" / f"{cname}.json", prof)
            if use_now:
                with self.lock:
                    self.calib = prof
                    self.active["calib"] = cname
                    self._save_active()
                    self._rebuild()
            self._train_progress("학습 녹화 렌더링 (약 10분 분량, 키 늦게 누르기 포함)", 0.06)
            sess = render(person, rng, training_script(rng), f"sim{seed}-학습", network=Network(),
                          key_lead_s=(0.0, 1.0), key_lag_s=(0.2, 1.2))
            kind = "학습" if use_now else "벤치"
            path = self.data / "sessions" / f"{time.strftime('%Y%m%d_%H%M%S')}_sim{seed}_{kind}.jsonl"
            header = {"created": time.strftime("%Y-%m-%d %H:%M:%S"), "source": "sim", "calib": cname,
                      "preset": preset.name, "sim_seed": seed, "auto_label": False, "generated": True,
                      "note": "시뮬 학습 녹화 (step3 흉내)" if use_now else "합성 벤치마크 (지금 보정·모델은 그대로)"}
            idx_of = {id(p): i for i, p in enumerate(sess.packets)}
            with PacketRecorder(path, header=header) as w:
                for _, pkt in sess.received():
                    i = idx_of[id(pkt)]
                    w.write(pkt, label=sess.keys[i] or None, sublabel=sess.key_subs[i] or None,
                            block_id=sess.blocks[i], truth=sess.truths[i].action)
            self.bus.publish("files", {})
            self.train_state["running"] = False
            name = tag or (f"sim{seed}_{preset.name}" if use_now
                           else f"rf_wrench_{preset.name}_bench_{time.strftime('%Y%m%d_%H%M%S')}")
            self.train([path.name], name, preset.name, activate=use_now)
        except Exception as e:
            self.train_state = {"running": False, "stage": "오류", "progress": 0.0, "error": str(e)}
            self.bus.publish("train", self.train_state)

    # ───────── 활성화 · 설정 ─────────

    def activate(self, model: Optional[str] = None, calib: Optional[str] = None, preset_name: Optional[str] = None) -> dict:
        with self.lock:
            if model is not None:
                if model == "":
                    self.clf = None
                    self.active["model"] = None
                else:
                    clf = WrenchClassifier.load(self.data / "models" / f"{Path(model).stem}.pkl")
                    self.clf = clf
                    self.active["model"] = Path(model).stem
                    if clf.preset and clf.preset != self.preset.name:
                        preset_name = clf.preset
            if preset_name is not None and preset_name != self.preset.name:
                self.preset = presets.get(preset_name)
                self.active["preset"] = preset_name
                if self.clf is not None and tuple(self.clf.feature_names) != tuple(self.preset.features):
                    self.clf, self.active["model"] = None, None
            if calib is not None:
                self.calib = load_calibration(self.data / "calib" / f"{Path(calib).stem}.json")
                self.active["calib"] = Path(calib).stem
            self.notice = ""
            self._apply_overrides()
            self._save_active()
            self._rebuild()
        self._publish_status()
        return {"ok": True}

    def get_config(self) -> dict:
        d = asdict(self.cfg)
        base = asdict(self.preset.config)
        return {"preset": self.preset.name, "values": {s: {k: d[s][k] for k in keys} for s, keys in TUNABLE.items()},
                "defaults": {s: {k: base[s][k] for k in keys} for s, keys in TUNABLE.items()},
                "overrides": self.active.get("overrides") or {}}

    def set_config(self, section: str, key: str, value) -> dict:
        if section not in TUNABLE or key not in TUNABLE[section]:
            return {"ok": False, "error": f"바꿀 수 없는 값: {section}.{key}"}
        cur = getattr(getattr(self.cfg, section), key)
        try:
            val = (str(value).lower() in ("1", "true", "on")) if isinstance(cur, bool) else type(cur)(value)
        except (TypeError, ValueError):
            return {"ok": False, "error": f"숫자가 아닙니다: {value}"}
        with self.lock:
            ov = self.active.setdefault("overrides", {}).setdefault(section, {})
            ov[key] = val
            self._apply_overrides()
            self._save_active()
            self.recognizer.cfg = self.cfg
            self.recognizer.fsm.cfg = self.cfg.hysteresis
            self.recognizer.mc_fsm.cfg = self.cfg.hysteresis
        return {"ok": True, **self.get_config()}

    def reset_config(self) -> dict:
        with self.lock:
            self.active["overrides"] = {}
            self._apply_overrides()
            self._save_active()
            self.recognizer.cfg = self.cfg
            self.recognizer.fsm.cfg = self.cfg.hysteresis
            self.recognizer.mc_fsm.cfg = self.cfg.hysteresis
        return {"ok": True, **self.get_config()}

    def display_test(self, state: int, hold_s: float = 2.0) -> dict:
        """보조자 화면 시험: hold_s 초 동안 판단 결과 대신 이 상태를 보낸다 (0.1초마다 오는 판단이 덮어쓰지 않게)."""
        state = int(state)
        self._hold = (time.time() + hold_s, state)
        ok = self.display.send(state, 100 if state else 0)
        return {"ok": ok, "error": "" if ok else (self.display.error or "보조자 Pico 가 아직 HELLO 를 보내지 않았습니다")}

    def set_diag(self, **kw) -> dict:
        """대시보드 진단 스위치 (EMG 고역 필터 · 60 Hz 노치 · 물리 문턱 · 켜기·끄기 안정화).
        저장하지 않는다: 허브를 다시 켜면 모두 켜진다. 꺼져 있으면 작업대 위쪽 알림에 표시된다."""
        with self.lock:
            for k, v in kw.items():
                if k in self.diag:
                    self.diag[k] = bool(v)
            self._apply_overrides()
            self._rebuild()
        self._publish_status()
        return {"ok": True, "diag": dict(self.diag)}

    def delete_model(self, name: str) -> dict:
        """모델 파일(.pkl)과 리포트(.json)를 지운다. 지금 쓰는 모델이면 먼저 '모델 없음'으로 바꾼다."""
        stem = Path(name).stem
        p = self.data / "models" / f"{stem}.pkl"
        if not p.exists():
            return {"ok": False, "error": f"모델 파일이 없습니다: {stem}.pkl"}
        if self.active.get("model") == stem:
            self.activate(model="")
        p.unlink()
        if p.with_suffix(".json").exists():
            p.with_suffix(".json").unlink()
        self.bus.publish("files", {})
        return {"ok": True}

    # ───────── 파일 ─────────

    def files(self) -> dict:
        def stat(p: Path) -> dict:
            st = p.stat()
            return {"name": p.name, "size_kb": round(st.st_size / 1024, 1), "mtime": time.strftime("%m-%d %H:%M", time.localtime(st.st_mtime))}

        sessions = []
        for p in sorted((self.data / "sessions").glob("*.jsonl"), key=lambda x: x.stat().st_mtime, reverse=True):
            d = stat(p)
            try:
                with p.open("r", encoding="utf-8") as fp:
                    first = fp.readline()
                d["header"] = json.loads(first).get("header", {}) if first.startswith('{"header"') else {}
            except (OSError, ValueError):
                d["header"] = {}
            d["seconds"] = self._session_seconds(p)
            sessions.append(d)
        models = []
        for p in sorted((self.data / "models").glob("*.pkl"), key=lambda x: x.stat().st_mtime, reverse=True):
            d = stat(p)
            js = p.with_suffix(".json")
            if js.exists():
                try:
                    meta = json.loads(js.read_text(encoding="utf-8"))
                    rep = meta.get("report") or {}
                    d.update({"preset": meta.get("preset"), "counts": meta.get("counts"), "sessions": meta.get("sessions"),
                              "accuracy": rep.get("rf_accuracy"), "recall": rep.get("wrench_recall"),
                              "precision": rep.get("wrench_precision"), "summary": meta.get("summary", "")})
                except ValueError:
                    pass
            models.append(d)
        calibs = [stat(p) for p in sorted((self.data / "calib").glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)]
        reports = [stat(p) for p in sorted((self.data / "reports").glob("*.md"), key=lambda x: x.stat().st_mtime, reverse=True)]
        return {"sessions": sessions, "models": models, "calib": calibs, "reports": reports,
                "active": {k: self.active.get(k) for k in ("preset", "calib", "model")}}

    def _session_seconds(self, p: Path) -> float:
        """녹화 길이 = 패킷 줄 수 × 0.02 초. 파일이 바뀌지 않았으면 다시 세지 않는다."""
        mtime = p.stat().st_mtime
        hit = self._len_cache.get(p.name)
        if hit and hit[0] == mtime:
            return hit[1]
        with p.open("rb") as fp:
            n = sum(1 for line in fp if not line.startswith(b'{"header"'))
        sec = round(n * 0.02, 1)
        self._len_cache[p.name] = (mtime, sec)
        return sec

    def read_report(self, name: str) -> str:
        p = self.data / "reports" / Path(name).name
        return p.read_text(encoding="utf-8") if p.exists() and p.suffix == ".md" else ""
