"""패킷이 들어오는 곳 세 가지. 모두 같은 콜백 emit(pkt, truth, tag) 로 허브에 넘긴다.

  SimSource     현실 시뮬레이터(sim/)가 사람 한 명을 실시간(50 Hz)으로 흉내 낸다. 버튼으로 다음 동작을 고른다.
  UdpSource     실제 숙련자 Pico 가 보내는 'W1' 패킷 (UDP 6100)
  ReplaySource  data/sessions/*.jsonl 녹화를 실시간 속도로 다시 흘린다
"""

from __future__ import annotations

import select
import socket
import threading
import time
from pathlib import Path
from typing import Callable, List, Optional, Tuple

import numpy as np

Emit = Callable[..., None]


class _Paced:
    """보낸 시각(ms)에 맞춰 실제 시간으로 내보내기."""

    def __init__(self, speed: float = 1.0) -> None:
        self.speed = speed
        self.t0: Optional[float] = None
        self.base: Optional[int] = None

    def wait(self, t_ms: int, stop: threading.Event) -> bool:
        if self.t0 is None or self.base is None:
            self.t0, self.base = time.perf_counter(), t_ms
        target = self.t0 + (t_ms - self.base) / 1000.0 / self.speed
        while not stop.is_set():
            dt = target - time.perf_counter()
            if dt <= 0:
                return True
            if dt > 0.25:                      # 너무 밀렸으면 (PC 가 잠깐 멈춤 등) 기준을 다시 잡는다
                time.sleep(0.05)
                continue
            time.sleep(min(dt, 0.02))
        return False

    def rebase(self) -> None:
        self.t0 = self.base = None


class SimSource:
    kind = "sim"

    def __init__(self, seed: int = 1, network: str = "normal", finger_set: str = "TIMP") -> None:
        from ..sim.scenarios import HARSH, PERFECT, LiveWorld, Network
        self.seed = seed
        self.network_name = network
        self.world = LiveWorld(seed=seed, finger_set=finger_set)
        self.net = {"normal": Network(), "bad": HARSH, "perfect": PERFECT}.get(network, Network())
        self.rng = np.random.default_rng(seed + 7)
        self._front: List[Tuple[str, float, str]] = []
        self._lock = threading.Lock()
        self._cut = threading.Event()
        self.current = ("idle_rest", "")
        self.seg_started = time.time()
        self.seg_dur = 0.0

    @property
    def person(self):
        return self.world.person

    def set_network(self, name: str) -> None:
        from ..sim.scenarios import HARSH, PERFECT, Network
        self.network_name = name
        self.net = {"normal": Network(), "bad": HARSH, "perfect": PERFECT}.get(name, Network())

    def request(self, action: str, dur: float, tag: str = "", front: bool = False, cut: bool = False) -> None:
        """다음 동작 예약. cut=True 면 지금 동작을 바로 끊고 시작한다 (버튼을 누르자마자 바뀌게)."""
        with self._lock:
            if front:
                self._front.insert(0, (action, dur, tag))
            else:
                self._front.append((action, dur, tag))
        if cut:
            self._cut.set()

    def clear_requests(self) -> None:
        with self._lock:
            self._front.clear()

    def queued(self) -> List[str]:
        with self._lock:
            return [a for a, _, _ in self._front]

    def _next(self):
        from ..sim.actions import perform
        from ..sim.scenarios import _calib_grip
        with self._lock:
            item = self._front.pop(0) if self._front else None
        if item is None:
            seg = self.world.next_segment()
            return seg, ""
        action, dur, tag = item
        self.world.current = action
        seg = _calib_grip(self.world.ctx, dur) if action == "calib_grip" else perform(self.world.ctx, action, dur)
        return seg, tag

    def run(self, emit: Emit, stop: threading.Event) -> None:
        pace = _Paced()
        while not stop.is_set():
            seg, tag = self._next()
            pk, tr = self.world.rig.render(seg)
            if not pk:
                continue
            keep, arrive = self.net.apply(self.rng, pk)
            self.current = (seg.action, tag)
            self.seg_started, self.seg_dur = time.time(), len(pk) * 0.02
            cut_at = None
            for i, t_arr in zip(keep, arrive):
                if cut_at is None and i > 0 and self._cut.is_set():
                    self._cut.clear()
                    cut_at = self._quiet_index(seg, i, len(pk))
                if cut_at is not None and i >= cut_at:
                    self._cut_at(seg, len(pk), i)
                    pace.rebase()
                    break
                if not pace.wait(int(t_arr), stop):
                    return
                emit(pk[i], truth=tr[i], tag=tag)

    @staticmethod
    def _quiet_index(seg, i: int, n_packets: int, max_wait: int = 50) -> int:
        """끊을 순간 고르기: 지금부터 1초 안에서 손이 가장 덜 움직이는 패킷 (라쳇이면 왕복이 꺾이는 순간).

        다음 동작은 손이 멈춘 상태에서 시작하므로, 빨리 움직이는 중에 끊으면 한 프레임 동안
        가짜 충격(수십 °/s, 2 g 이상)이 생긴다. 충분히 조용하면(30 °/s, 5 cm/s 미만) 바로 끊는다.
        """
        best, best_cost = i, float("inf")
        for j in range(i, min(n_packets, i + max_wait)):
            k = 20 * j
            if k < 2:
                continue
            c = (np.trace(seg.R[k - 2].T @ seg.R[k - 1]) - 1.0) / 2.0
            w_dps = np.degrees(np.arccos(np.clip(c, -1.0, 1.0))) * 1000.0
            v = float(np.linalg.norm(seg.p[k - 1] - seg.p[k - 2])) * 1000.0
            cost = w_dps / 30.0 + v / 0.05
            if cost < 1.0:
                return j
            if cost < best_cost:
                best, best_cost = j, cost
        return best

    def _cut_at(self, seg, n_packets: int, i: int) -> None:
        """패킷 i 앞에서 지금 동작을 끊는다.

        동작 한 토막은 미리 통째로 만들어 두므로, 손 상태(자세·위치·힘·근육)와 센서 시계·순번을
        끊은 순간으로 되돌려야 다음 동작이 튀지 않고(가짜 회전·충격 없이) 이어진다.
        """
        k = 20 * i                                  # 이미 지나간 1 kHz 샘플 수 (패킷 = 20샘플)
        ctx, rig = self.world.ctx, self.world.rig
        ctx.R, ctx.p = seg.R[k - 1].copy(), seg.p[k - 1].copy()
        ctx.F, ctx.A = seg.force[k - 1].copy(), seg.act[k - 1].copy()
        rig._prev_R = seg.R[k - 1:k].copy()
        rig._prev_p = seg.p[k - 2:k].copy()
        unsent = n_packets - i
        rig.t_ms -= 20 * unsent
        rig.seq -= unsent

    def info(self) -> dict:
        from ..sim.actions import ACTIONS
        a, tag = self.current
        return {
            "kind": self.kind, "seed": self.seed, "network": self.network_name,
            "action": a, "action_ko": ACTIONS[a].name_ko if a in ACTIONS else ("보정: 꽉 쥐기" if a == "calib_grip" else a),
            "auto": self.world.auto, "queue": self.queued(), "tag": tag,
            "seg_left_s": max(0.0, self.seg_dur - (time.time() - self.seg_started)),
        }


class UdpSource:
    kind = "live"

    def __init__(self, port: int = 6100) -> None:
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        # SO_REUSEADDR 를 쓰지 않는다: Windows 에서는 다른 허브가 쓰는 포트를 빼앗아 패킷이 둘로 갈린다 → 두 번째 허브는 '사용 중'으로 실패해야 한다
        self.sock.bind(("0.0.0.0", port))      # 다른 프로그램(대시보드 허브·step5 등)이 쓰고 있으면 여기서 실패한다
        self.sender: Optional[str] = None
        self.bad = 0

    def run(self, emit: Emit, stop: threading.Event) -> None:
        from ..link.packets import parse_sensor_packet
        try:
            while not stop.is_set():
                ready, _, _ = select.select([self.sock], [], [], 0.2)
                if not ready:
                    continue
                try:
                    data, addr = self.sock.recvfrom(2048)
                    pkt = parse_sensor_packet(data)
                except (OSError, ValueError):
                    self.bad += 1
                    continue
                self.sender = addr[0]
                emit(pkt, truth=None, tag="")
        finally:
            self.sock.close()

    def info(self) -> dict:
        return {"kind": self.kind, "port": self.port, "sender": self.sender, "bad": self.bad}


class ReplaySource:
    kind = "replay"

    def __init__(self, path: Path, speed: float = 1.0, loop: bool = True) -> None:
        from ..link.recording import PacketReplayer
        self.path = Path(path)
        self.rep = PacketReplayer(self.path)
        self.speed = speed
        self.loop = loop
        self.pos = 0
        self.total = 0

    def run(self, emit: Emit, stop: threading.Event) -> None:
        from ..sim.actions import ACTIONS
        while not stop.is_set():
            pace = _Paced(self.speed)
            self.pos = 0
            for pkt, lab, sub, blk, truth in self.rep.iter_with_truth():
                if not pace.wait(pkt.t_ms, stop):
                    return
                self.pos += 1
                emit(pkt, truth=truth or None, tag="", label=lab)
            self.total = self.pos
            if not self.loop:
                return

    def info(self) -> dict:
        return {"kind": self.kind, "file": self.path.name, "pos_s": round(self.pos * 0.02, 1),
                "total_s": round(self.total * 0.02, 1) if self.total else None, "speed": self.speed}


class DisplayLink:
    """보조자 Pico (GC9A01) 로 'WR' 결과 보내기. Pico 가 UDP 6101 로 'HELLO' 를 보내면 주소를 안다."""

    FLAG_STALE = 0x01

    def __init__(self, port: int = 6101, enabled: bool = True) -> None:
        self.port = port
        self.addr: Optional[Tuple[str, int]] = None
        self.error = ""
        self.rtt_ms: Optional[float] = None
        self.rtt_hist: List[float] = []      # 최근 RTT 중앙값들 (대시보드 최대값 표시용)
        self.last_seen = 0.0                 # 보조자 Pico 가 마지막으로 HELLO·되돌림을 보낸 시각
        self.sent = 0
        self._rtts: List[int] = []
        self.sock = None
        if not enabled:
            self.error = "UDP 꺼짐 (--no-udp)"
            return
        try:
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self.sock.bind(("0.0.0.0", port))
        except OSError as e:
            self.sock = None
            self.error = f"UDP {port} 사용 중 (대시보드 허브·step5 등 다른 허브가 켜져 있으면 끄세요): {e}"
            return
        threading.Thread(target=self._listen, daemon=True).start()

    def _listen(self) -> None:
        from ..link.packets import RESULT_MAGIC, RESULT_STRUCT, now_ms
        while True:
            try:
                data, addr = self.sock.recvfrom(64)
            except OSError:
                time.sleep(0.2)
                continue
            if data == b"HELLO":
                self.addr = addr
                self.last_seen = time.time()
            elif len(data) == RESULT_STRUCT.size and data[:2] == RESULT_MAGIC:
                self.last_seen = time.time()
                self._rtts.append((now_ms() - RESULT_STRUCT.unpack(data)[5]) & 0xFFFFFFFF)
                if len(self._rtts) >= 10:
                    self.rtt_ms = float(sorted(self._rtts)[len(self._rtts) // 2])
                    self.rtt_hist = (self.rtt_hist + [self.rtt_ms])[-60:]
                    self._rtts.clear()

    def send(self, state: int, prob_pct: int, flags: int = 0) -> bool:
        if self.sock is None or self.addr is None:
            return False
        from ..link.packets import pack_result_packet
        try:
            self.sock.sendto(pack_result_packet(state=state, prob_pct=prob_pct, flags=flags), self.addr)
            self.sent += 1
            return True
        except OSError:
            return False

    def info(self) -> dict:
        return {"port": self.port, "addr": self.addr[0] if self.addr else None, "rtt_ms": self.rtt_ms,
                "seen_s": round(time.time() - self.last_seen, 1) if self.last_seen else None,
                "sent": self.sent, "error": self.error}


_finder_started = False


def start_finder(port: int = 6002) -> str:
    """Pico 의 PC 찾기("SH?")에 "SH!" 로 답한다. 한 번만 띄운다."""
    global _finder_started
    if _finder_started:
        return ""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("0.0.0.0", port))           # SO_REUSEADDR 없이: 다른 허브가 쓰면 실패
    except OSError as e:
        return f"UDP {port} 사용 중 (다른 허브가 켜져 있으면 끄세요): {e}"

    def _loop() -> None:
        while True:
            try:
                data, addr = s.recvfrom(16)
                if data == b"SH?":
                    s.sendto(b"SH!", addr)
            except OSError:
                time.sleep(0.2)

    threading.Thread(target=_loop, daemon=True).start()
    _finder_started = True
    return ""
