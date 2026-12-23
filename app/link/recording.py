"""원시 패킷 녹화(JSONL)와 다시 재생.

한 번 녹화해 두면 필터·문턱·특징·모델을 바꿔도 장갑을 다시 끼지 않고 같은 데이터로 다시 돌려 볼 수 있다.

파일 형식 (data/sessions/*.jsonl, 한 줄 = JSON 하나)
  첫 줄(선택) {"header": {"created": ..., "source": "live|sim|replay", "calib": "보정 파일 이름", "preset": "v3", ...}}
  그다음 줄마다 패킷 하나 (50 Hz). 쉬는 구간도 빠짐없이 기록한다 (label = null).
    {"ts", "seq", "t_ms", "label", "sublabel", "block_id", "emg1"[20], "emg2"[20], "frames"[2], "truth"(시뮬일 때 실제 동작)}
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Dict, Iterator, Optional, Tuple

from .packets import SensorPacket


class PacketRecorder:
    def __init__(self, path: Path, header: Optional[Dict] = None) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        is_new = not self.path.exists() or self.path.stat().st_size == 0
        self._fp = self.path.open("a", encoding="utf-8")
        self.count = 0
        if header is not None and is_new:
            self._fp.write(json.dumps({"header": header}, ensure_ascii=False) + "\n")

    def write(
        self,
        pkt: SensorPacket,
        label: Optional[str] = None,
        sublabel: Optional[str] = None,
        block_id: int = 0,
        truth: Optional[str] = None,
    ) -> None:
        rec = {
            "ts": round(time.time(), 4),
            "seq": pkt.seq,
            "t_ms": pkt.t_ms,
            "label": label,
            "sublabel": sublabel,
            "block_id": block_id,
            "emg1": list(pkt.emg1),
            "emg2": list(pkt.emg2),
            "frames": [
                {
                    "fmg": list(fr["fmg"]),
                    "tip": list(fr["tip"]),
                    "acc_g": [round(x, 5) for x in fr["acc_g"]],
                    "gyro_dps": [round(x, 4) for x in fr["gyro_dps"]],
                }
                for fr in pkt.slow_frames
            ],
        }
        if truth is not None:
            rec["truth"] = truth
        self._fp.write(json.dumps(rec, separators=(",", ":")) + "\n")
        self.count += 1
        if self.count % 25 == 0:
            self._fp.flush()

    def close(self) -> None:
        if not self._fp.closed:
            self._fp.flush()
            self._fp.close()

    def __enter__(self) -> "PacketRecorder":
        return self

    def __exit__(self, *args) -> None:
        self.close()


def _packet_from(rec: Dict) -> SensorPacket:
    frames = tuple(
        {
            "fmg": tuple(float(x) for x in fr["fmg"]),
            "tip": tuple(float(x) for x in fr["tip"]),
            "acc_g": tuple(float(x) for x in fr["acc_g"]),
            "gyro_dps": tuple(float(x) for x in fr["gyro_dps"]),
        }
        for fr in rec["frames"]
    )
    return SensorPacket(
        seq=int(rec["seq"]),
        t_ms=int(rec["t_ms"]),
        emg1=tuple(int(x) for x in rec["emg1"]),
        emg2=tuple(int(x) for x in rec["emg2"]),
        slow_frames=frames,
    )


class PacketReplayer:
    """녹화 파일을 (패킷, 라벨, 세부 라벨, 블록 번호) 로 하나씩 돌려준다. 머리말은 .header."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.header: Dict = {}
        with self.path.open("r", encoding="utf-8") as fp:
            first = fp.readline().strip()
        if first.startswith('{"header"'):
            self.header = json.loads(first).get("header", {})

    def __iter__(self) -> Iterator[Tuple[SensorPacket, Optional[str], Optional[str], int]]:
        for pkt, lab, sub, blk, _ in self.iter_with_truth():
            yield pkt, lab, sub, blk

    def iter_with_truth(self) -> Iterator[Tuple[SensorPacket, Optional[str], Optional[str], int, Optional[str]]]:
        with self.path.open("r", encoding="utf-8") as fp:
            for line in fp:
                line = line.strip()
                if not line or line.startswith('{"header"'):
                    continue
                rec = json.loads(line)
                yield _packet_from(rec), rec.get("label"), rec.get("sublabel"), int(rec.get("block_id", 0)), rec.get("truth")
