"""문턱·안정화 값 고르기: 감지율·지연·오탐의 맞교환을 표로 본다.

특징과 RF 확률을 한 번만 계산해 저장하고, 물리 문턱과 안정화 설정만 바꿔 가며 다시 채점한다.
튜닝용 사람(시드 200~)과 최종 비교용 사람(check.py, 시드 100~)을 따로 써서, 고른 값이 우연히 맞은 게 아닌지 확인한다.

실행 (저장소 루트에서)
  uv run python -m Hands_WRENCH.sim.tune --people 6 --minutes 3
"""

from __future__ import annotations

import argparse
import itertools
import os
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Dict, List, Tuple

from ..engine import presets
from .scenarios import make_day, make_other_day
from .scoring import EngineSystem, ScoredSession, cache_frames, replay, score, summarize

CONDS = ("same", "other", "harsh")


def build_cache(job: Tuple[int, float, str]) -> Dict:
    seed, minutes, preset = job
    day = make_day(seed, f"튜닝{seed}", test_minutes=minutes)
    other = make_other_day(day, seed + 1000, minutes)
    harsh = make_other_day(day, seed + 2000, minutes, harsh=True)
    sysm = EngineSystem(preset)
    sysm.calibrate(day.calib_rest, day.calib_grip)
    sysm.train(sysm.dataset(day.train))
    out = {}
    for cond, (rest, grip, sess) in zip(CONDS, [(day.calib_rest, day.calib_grip, day.tests[0]), other, harsh]):
        sysm.calibrate(rest, grip)
        out[cond] = (ScoredSession(sess.name, sess.truths), cache_frames(sysm, sess))
    return out


def evaluate(caches: List[Dict], cfg) -> Dict[str, Dict]:
    res = {}
    for cond in CONDS:
        res[cond] = summarize([score(s, replay(frames, cfg)) for c in caches for s, frames in [c[cond]]])
    res["all"] = summarize([score(s, replay(frames, cfg)) for c in caches for cond in CONDS for s, frames in [c[cond]]])
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description="문턱·안정화 값 격자 탐색")
    ap.add_argument("--people", type=int, default=6)
    ap.add_argument("--minutes", type=float, default=3.0)
    ap.add_argument("--seed", type=int, default=200)
    ap.add_argument("--preset", default="v3")
    args = ap.parse_args()

    t0 = time.perf_counter()
    jobs = [(args.seed + i, args.minutes, args.preset) for i in range(args.people)]
    with ProcessPoolExecutor(max_workers=min(len(jobs), max(1, (os.cpu_count() or 4) - 2))) as ex:
        caches = list(ex.map(build_cache, jobs))
    print(f"[캐시] {args.people}명 × 3조건 준비 {time.perf_counter() - t0:.0f}초")

    base = presets.get(args.preset).config
    grid = {
        "lever_trust_fit": (0.30, 0.15),
        "min_reversals": (0, 1),
        "min_theta_grip_deg": (0.0, 25.0, 40.0),
        "enter_frames": (3, 5),
        "enter_prob": (0.65, 0.75),
    }
    rows = []
    for vals in itertools.product(*grid.values()):
        kv = dict(zip(grid, vals))
        cfg = replace(base,
                      gate=replace(base.gate, lever_trust_fit=kv["lever_trust_fit"], min_reversals=kv["min_reversals"],
                                   min_theta_grip_deg=kv["min_theta_grip_deg"]),
                      hysteresis=replace(base.hysteresis, enter_frames=kv["enter_frames"], enter_prob=kv["enter_prob"]))
        r = evaluate(caches, cfg)
        rows.append((kv, r))
    rows.sort(key=lambda kr: (-round(kr[1]["all"]["recall"], 3), kr[1]["all"]["fa_per_10min"]))
    print(f"{'설정':58s} | 감지  지연중앙 화면  | 오탐/10분 (같은/다른/나쁜) | 꺼짐/판 유지")
    for kv, r in rows:
        a = r["all"]
        tag = (f"trust {kv['lever_trust_fit']:.2f} rev {kv['min_reversals']} θg {kv['min_theta_grip_deg']:>4.0f} "
               f"enter {kv['enter_frames']}×{kv['enter_prob']:.2f}")
        print(f"{tag:58s} | {a['recall'] * 100:4.0f}% {a['latency_med_s']:5.2f}s {a['screen_latency_med_s']:5.2f}s | "
              f"{a['fa_per_10min']:5.1f} ({r['same']['fa_per_10min']:4.1f}/{r['other']['fa_per_10min']:4.1f}/{r['harsh']['fa_per_10min']:4.1f}) "
              f"| {a['dropouts_per_bout']:.2f} {a['coverage'] * 100:3.0f}%")
    print(f"총 {time.perf_counter() - t0:.0f}초")


if __name__ == "__main__":
    main()
