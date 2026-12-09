"""녹화(원시 패킷 + 라벨) → 학습 데이터(특징 행렬) 만들기.

실제 녹화(data/sessions/*.jsonl)와 시뮬레이터 세션이 똑같이 이 함수를 쓴다.
  - 패킷을 도착 순서대로 판단기와 같은 추출기에 흘린다 (쉬는 구간도 끊김 없이 흘려야 창이 실제와 같다)
  - 판단 시점(10 Hz)마다 그 순간의 라벨이 있으면 한 줄을 만든다
  - 라벨 보호: 라벨 블록 앞 label_guard_s 초, 뒤 label_tail_s 초는 뺀다 (presets.py 설명 참고)
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable, List, Optional, Sequence, Tuple

from ..link.packets import SensorPacket
from .calibration import CalibrationProfile
from .features import DualWindowExtractor
from .presets import Preset


@dataclass
class Dataset:
    X: List[List[float]] = field(default_factory=list)
    y: List[str] = field(default_factory=list)
    blocks: List[int] = field(default_factory=list)
    subs: List[str] = field(default_factory=list)

    def extend(self, other: "Dataset", block_offset: int = 0) -> None:
        self.X += other.X
        self.y += other.y
        self.blocks += [b + block_offset for b in other.blocks]
        self.subs += other.subs

    def counts(self) -> dict:
        out: dict = {}
        for lab in self.y:
            out[lab] = out.get(lab, 0) + 1
        return out


# (패킷, 라벨 또는 "", 세부 라벨, 블록 번호)
Record = Tuple[SensorPacket, str, str, int]


def run_positions(labels: Sequence[str], blocks: Sequence[int]) -> Tuple[List[int], List[int]]:
    """패킷마다: 같은 라벨 블록이 시작된 지 몇 패킷째인지, 끝까지 몇 패킷 남았는지."""
    n = len(labels)
    pos, left = [0] * n, [0] * n
    start = 0
    for i in range(1, n + 1):
        if i == n or labels[i] != labels[start] or blocks[i] != blocks[start]:
            for j in range(start, i):
                pos[j], left[j] = j - start, i - 1 - j
            start = i
    return pos, left


def build_dataset(records: Sequence[Record], calib: CalibrationProfile, preset: Preset,
                  progress: Optional[callable] = None) -> Dataset:
    cfg = preset.config
    ext = DualWindowExtractor(calib=calib, cfg=cfg)
    labels = [r[1] or "" for r in records]
    blocks = [r[3] for r in records]
    pos, left = run_positions(labels, blocks)
    hz = cfg.sampling.packet_hz
    head, tail = preset.label_guard_s * hz, preset.label_tail_s * hz
    every = cfg.sampling.packets_per_infer
    ds = Dataset()
    n = len(records)
    for i, (pkt, lab, sub, blk) in enumerate(records):
        before = ext.packet_count
        if not ext.push_packet(pkt.emg1, pkt.emg2, pkt.slow_frames, seq=pkt.seq):
            continue
        if progress is not None and i % 2500 == 0:
            progress(i / max(n, 1))
        if not ext.ready or (ext.packet_count // every) == (before // every):
            continue
        if not lab or lab not in preset.classes or pos[i] < head or left[i] < tail:
            continue
        f = ext.extract_dict()
        ds.X.append([f[k] for k in preset.features])
        ds.y.append(lab)
        ds.blocks.append(blk)
        ds.subs.append(sub or lab)
    return ds


def records_from_jsonl(path) -> Tuple[dict, List[Record]]:
    """data/sessions/*.jsonl 읽기 → (머리말, 기록 목록)."""
    from ..link.recording import PacketReplayer
    rep = PacketReplayer(path)
    recs: List[Record] = [(pkt, lab or "", sub or "", blk) for pkt, lab, sub, blk in rep]
    return rep.header, recs
