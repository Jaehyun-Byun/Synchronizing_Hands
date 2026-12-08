"""세션 만들기: 보정 → 학습 녹화(step3 흉내) → 실제 조립 작업(EKET) 흐름, 그리고 Wi-Fi 손상.

세션 = 동작 순서(대본)를 SensorRig 로 렌더링한 패킷 줄 + 패킷별 정답 + 도착 시각.
  - 학습 녹화  : 숫자 키로 라벨을 붙이며 동작별로 20~26초씩. 키를 누른 순간부터 라벨이 붙으므로
                 다가가는 동작·늦게 뗀 키 때문에 블록 앞뒤가 섞인다 (실제와 같다).
  - 조립 작업  : 설명서 넘기기 → 판 옮기기 → 잡고 버티기 → 목심 누르기 → 망치 → 육각렌치·렌치 …
                 학습 때 안 한 동작(걷기·폰·뚜껑·문고리)도 섞인다. 평가는 이 세션으로 한다.
  - Wi-Fi     : 평소 손실 + 가끔 몰아서 끊김(버스트) + 지연·튐. 패킷 순서는 유지.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, Iterator, List, Optional, Sequence, Tuple

import numpy as np

from ..link.packets import SensorPacket
from .actions import ACTIONS, Ctx, Track, _activation, _grip, perform
from .world import Person, Segment, SensorRig, Truth, don, sample_person


# ───────────────────────── 대본 ─────────────────────────

TRAIN_PLAN: Tuple[Tuple[str, int], ...] = (
    ("idle_rest", 3),
    ("wrench_ratchet", 3),
    ("wrench_spanner", 3),
    ("wrench_thumb", 2),
    ("allen_key", 3),
    ("hold_still", 2),
    ("press_dowel", 2),
    ("wave_gesture", 2),
    ("wave_hello", 1),
    ("screwdriver", 2),
    ("hammer", 2),
)


def training_script(rng: np.random.Generator, plan: Sequence[Tuple[str, int]] = TRAIN_PLAN,
                    block_s: Tuple[float, float] = (18.0, 26.0)) -> List[Tuple[str, float, bool]]:
    """(동작, 길이, 녹화 중?) 목록. 블록 사이에는 녹화하지 않는 쉬는 시간."""
    blocks = [a for a, k in plan for _ in range(k)]
    rng.shuffle(blocks)
    out: List[Tuple[str, float, bool]] = [("idle_rest", 3.0, False)]
    for a in blocks:
        out.append((a, float(rng.uniform(*block_s)), True))
        out.append((str(rng.choice(["idle_rest", "reach"])), float(rng.uniform(2.5, 5.0)), False))
    return out


def assembly_script(rng: np.random.Generator, minutes: float = 6.0) -> List[Tuple[str, float, bool]]:
    """EKET 수납장 조립 흐름 (+ 일상 동작). 평가용이라 녹화 표시는 없다."""
    u = lambda a, b: float(rng.uniform(a, b))
    seq: List[Tuple[str, float, bool]] = [("idle_rest", u(3, 6), False)]
    total = lambda: sum(d for _, d, _ in seq)
    tools = ["allen_key", "allen_key", "allen_key", "wrench_ratchet", "wrench_spanner", "wrench_thumb", "wrench_stiff"]
    while total() < minutes * 60.0:
        seq.append(("page_flip", u(4, 9), False))
        seq.append(("pick_place", u(3, 4), False))
        if rng.random() < 0.7:
            seq.append(("hold_still", u(3, 8), False))
        seq.append(("press_dowel", u(3, 6), False))
        if rng.random() < 0.5:
            seq.append(("hammer", u(2, 5), False))
        for _ in range(int(rng.integers(1, 3))):
            seq.append((str(rng.choice(tools)), u(4, 14), False))
            seq.append((str(rng.choice(["idle_rest", "reach"])), u(1, 4), False))
        if rng.random() < 0.6:
            seq.append(("screwdriver", u(4, 10), False))
        if rng.random() < 0.4:
            seq.append(("carry_walk", u(4, 8), False))
        if rng.random() < 0.35:
            seq.append(("phone_tap", u(3, 6), False))
        if rng.random() < 0.4:
            seq.append((str(rng.choice(["wave_gesture", "wave_hello"])), u(2, 4), False))
        if rng.random() < 0.15:
            seq.append(("bottle_cap", u(3, 5), False))
        if rng.random() < 0.1:
            seq.append(("door_knob", u(3, 4), False))
        seq.append(("reach", u(1, 2), False))
        seq.append(("idle_rest", u(2, 5), False))
    return seq


# ───────────────────────── Wi-Fi ─────────────────────────

@dataclass
class Network:
    """숙련자 Pico → PC 구간 (UDP 6100, 50 Hz)."""

    loss: float = 0.015            # 평소 손실률 (지난번 실측 1.6 %)
    burst_every_s: float = 30.0    # 몰아서 끊기는 평균 간격
    burst_len_s: float = 0.15      # 몰아서 끊기는 평균 길이
    burst_loss: float = 0.85
    delay_ms: float = 6.0
    jitter_ms: float = 4.0
    spike_p: float = 0.01          # 가끔 큰 지연
    spike_ms: float = 120.0

    def apply(self, rng: np.random.Generator, packets: Sequence[SensorPacket]) -> Tuple[List[int], List[int]]:
        """도착하는 패킷 번호와 도착 시각 [ms] (보낸 시각 기준)."""
        p_gb = 0.02 / max(self.burst_every_s, 1e-3)
        p_bg = 0.02 / max(self.burst_len_s, 1e-3)
        bad = False
        keep: List[int] = []
        arrive: List[int] = []
        last = -1e9
        for i, pkt in enumerate(packets):
            bad = (rng.random() >= p_bg) if bad else (rng.random() < p_gb)
            if rng.random() < (self.burst_loss if bad else self.loss):
                continue
            d = self.delay_ms + rng.exponential(self.jitter_ms)
            if rng.random() < self.spike_p:
                d += rng.uniform(0.3, 1.0) * self.spike_ms
            t = max(pkt.t_ms + d, last)
            last = t
            keep.append(i)
            arrive.append(int(round(t)))
        return keep, arrive


PERFECT = Network(loss=0.0, burst_every_s=1e9, delay_ms=1.0, jitter_ms=0.0, spike_p=0.0)
HARSH = Network(loss=0.05, burst_every_s=12.0, burst_len_s=0.35, spike_p=0.03, spike_ms=250.0)


# ───────────────────────── 세션 ─────────────────────────

@dataclass
class Session:
    name: str
    person: Person
    packets: List[SensorPacket]            # 보낸 패킷 전부 (손실 전)
    truths: List[Truth]
    keys: List[str]                        # 그 순간 눌려 있던 학습 라벨 ("" = 녹화 안 함)
    key_subs: List[str]
    blocks: List[int]                      # 녹화 블록 번호 (0 = 녹화 안 함)
    arrive_idx: List[int] = field(default_factory=list)   # 도착한 패킷 번호
    arrive_ms: List[int] = field(default_factory=list)

    @property
    def seconds(self) -> float:
        return len(self.packets) * 0.02

    def received(self) -> Iterator[Tuple[int, SensorPacket]]:
        """(도착 시각, 패킷) — 판단 엔진이 실제로 받는 순서."""
        if not self.arrive_idx:
            for p in self.packets:
                yield p.t_ms, p
            return
        for i, t in zip(self.arrive_idx, self.arrive_ms):
            yield t, self.packets[i]


def _calib_grip(ctx: Ctx, dur: float) -> Segment:
    """보정 2단계: 엄·검·중·소 손끝까지 꽉 쥐기."""
    trk = Track(ctx)
    Fg = _grip(ctx.person, (1.0, 1.0, 1.0, 1.0, 1.0), ctx.rng.uniform(0.8, 1.0))
    trk.hold(0.4, F1=Fg, A1=_activation(ctx.person, Fg, extra_f=0.1))
    trk.hold(dur, drift_deg=0.6, drift_cm=0.15)
    trk.hold(0.3, F1=np.zeros(5), A1=np.array([0.05, 0.04]))
    return trk.segment("calib_grip", "", "calib_grip")


def render(person: Person, rng: np.random.Generator, script: Sequence[Tuple[str, float, bool]], name: str,
           network: Optional[Network] = None, dlpf: Optional[bool] = None, finger_set: str = "TIMP",
           key_lead_s: Tuple[float, float] = (0.0, 0.0), key_lag_s: Tuple[float, float] = (0.0, 0.0),
           disturb: Optional[Dict[str, Tuple[float, float]]] = None,
           ctx: Optional[Ctx] = None, rig: Optional[SensorRig] = None) -> Session:
    """대본 → 패킷. 학습 녹화면 키를 조금 늦게/일찍 누르는 것까지 흉내 낸다."""
    ctx = ctx or Ctx.start(rng, person)
    rig = rig or SensorRig(person, rng, dlpf=dlpf, finger_set=finger_set)
    packets: List[SensorPacket] = []
    truths: List[Truth] = []
    keys: List[str] = []
    subs: List[str] = []
    blocks: List[int] = []
    block = 0
    disturb = disturb or {}
    for action, dur, recording in script:
        t_now = rig.t_ms / 1000.0
        if "sleeve_slip" in disturb and t_now >= disturb["sleeve_slip"][0]:
            rig.sleeve_slip = disturb["sleeve_slip"][1]
        if "hum" in disturb and t_now >= disturb["hum"][0]:
            rig.hum_boost = disturb["hum"][1]
        seg = _calib_grip(ctx, dur) if action == "calib_grip" else perform(ctx, action, dur)
        pk, tr = rig.render(seg)
        if recording:
            block += 1
        lab, sub = (seg.label, seg.sub) if recording else ("", "")
        lead = int(rng.uniform(*key_lead_s) / 0.02)
        lag = int(rng.uniform(*key_lag_s) / 0.02)
        for i, (p, t) in enumerate(zip(pk, tr)):
            packets.append(p)
            truths.append(t)
            keys.append(lab)
            subs.append(sub)
            blocks.append(block if recording else 0)
        if recording and lead:
            # 키를 동작보다 먼저 눌렀다: 직전 쉬는 구간 끝부분에도 라벨이 붙는다
            j0 = len(packets) - len(pk)
            for j in range(max(0, j0 - lead), j0):
                if not keys[j]:
                    keys[j], subs[j], blocks[j] = lab, sub, block
        if not recording and lag and keys and len(packets) > len(pk):
            # 0(멈춤)을 늦게 눌렀다: 쉬는 구간 앞부분에 직전 라벨이 남는다
            j0 = len(packets) - len(pk)
            prev = j0 - 1
            if keys[prev]:
                for j in range(j0, min(len(packets), j0 + lag)):
                    keys[j], subs[j], blocks[j] = keys[prev], subs[prev], blocks[prev]
    s = Session(name, person, packets, truths, keys, subs, blocks)
    if network is not None:
        s.arrive_idx, s.arrive_ms = network.apply(rng, packets)
    return s


def calibration(person: Person, rng: np.random.Generator, dlpf: Optional[bool] = None, finger_set: str = "TIMP"
                ) -> Tuple[List[SensorPacket], List[SensorPacket]]:
    """step1 흉내: 2초 힘 빼기 + 3초 꽉 쥐기. (각 구간 앞뒤 전환 부분은 버린다)"""
    ctx = Ctx.start(rng, person)
    rig = SensorRig(person, rng, dlpf=dlpf, finger_set=finger_set)
    rest_pk, _ = rig.render(perform(ctx, "idle_rest", 3.0))
    grip_pk, _ = rig.render(_calib_grip(ctx, 3.6))
    rest = rest_pk[-100:]                   # 마지막 2초
    grip = grip_pk[25:25 + 150]             # 쥐기 시작 0.5초 뒤부터 3초
    return rest, grip


@dataclass
class Day:
    """한 사람의 하루: 보정 + 학습 녹화 + 조립 작업 세션들."""

    person: Person
    calib_rest: List[SensorPacket]
    calib_grip: List[SensorPacket]
    train: Session
    tests: List[Session]


def make_day(seed: int, name: str, test_minutes: float = 5.0, dlpf: Optional[bool] = None, finger_set: str = "TIMP",
             with_train: bool = True, person: Optional[Person] = None) -> Day:
    """시드 하나로 재현 가능한 하루."""
    rng = np.random.default_rng(seed)
    person = person or sample_person(rng, name)
    rest, grip = calibration(person, rng, dlpf, finger_set)
    train = render(person, rng, training_script(rng), f"{name}-학습", network=Network(),
                   dlpf=dlpf, finger_set=finger_set, key_lead_s=(0.0, 1.0), key_lag_s=(0.2, 1.2)) if with_train else None
    tests = [render(person, rng, assembly_script(rng, test_minutes), f"{name}-조립(같은 날)", network=Network(),
                    dlpf=dlpf, finger_set=finger_set)]
    return Day(person, rest, grip, train, tests)


def make_other_day(day: Day, seed: int, test_minutes: float = 5.0, harsh: bool = False, dlpf: Optional[bool] = None,
                   finger_set: str = "TIMP") -> Tuple[List[SensorPacket], List[SensorPacket], Session]:
    """같은 사람이 다른 날 다시 착용: 새로 보정하고 조립 작업. harsh면 Wi-Fi 나쁨 + 중간에 슬리브 미끄러짐."""
    rng = np.random.default_rng(seed)
    person = don(day.person, rng)
    rest, grip = calibration(person, rng, dlpf, finger_set)
    script = assembly_script(rng, test_minutes)
    disturb = {"sleeve_slip": (test_minutes * 30.0, 0.25), "hum": (test_minutes * 20.0, 2.0)} if harsh else None
    tag = "다른 날·나쁜 Wi-Fi·슬리브 밀림" if harsh else "다른 날"
    s = render(person, rng, script, f"{person.name}-조립({tag})", network=HARSH if harsh else Network(),
               dlpf=dlpf, finger_set=finger_set, disturb=disturb)
    return rest, grip, s


# ───────────────────────── 실시간 스트림 (허브 SIM 모드용) ─────────────────────────

class LiveWorld:
    """끝없이 이어지는 시뮬레이션. 다음 동작을 고르거나(버튼) 자동 조립 흐름을 돈다."""

    def __init__(self, seed: int = 1, person: Optional[Person] = None, dlpf: Optional[bool] = None,
                 finger_set: str = "TIMP", network: Optional[Network] = None) -> None:
        self.rng = np.random.default_rng(seed)
        self.person = person or sample_person(self.rng, "시뮬 숙련자")
        self.ctx = Ctx.start(self.rng, self.person)
        self.rig = SensorRig(self.person, self.rng, dlpf=dlpf, finger_set=finger_set)
        self.network = network or Network()
        self.queue: List[Tuple[str, float]] = []
        self.auto = True
        self._script: List[Tuple[str, float, bool]] = []
        self.current: str = "idle_rest"

    def request(self, action: str, dur: float = 8.0) -> None:
        """다음에 할 동작을 끼워 넣는다 (지금 동작이 끝나면 바로)."""
        if action in ACTIONS or action == "calib_grip":
            self.queue.append((action, dur))

    def next_segment(self) -> Segment:
        if self.queue:
            action, dur = self.queue.pop(0)
        elif self.auto:
            if not self._script:
                self._script = assembly_script(self.rng, 3.0)
            action, dur, _ = self._script.pop(0)
        else:
            action, dur = "idle_rest", 2.0
        self.current = action
        if action == "calib_grip":
            return _calib_grip(self.ctx, dur)
        return perform(self.ctx, action, dur)

    def chunks(self) -> Iterator[Tuple[List[SensorPacket], List[Truth]]]:
        while True:
            seg = self.next_segment()
            yield self.rig.render(seg)
