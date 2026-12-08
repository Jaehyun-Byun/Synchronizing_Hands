"""현실 시뮬레이터로 판단 시스템 비교 (사건 단위 채점).

사람 N명(체형·힘·센서 착용 상태가 모두 다름) × 세 가지 조건의 EKET 조립 세션:
  같은 날   : 학습한 날 그대로
  다른 날   : 장갑·슬리브를 다시 착용 (센서 위치·압착·EMG 이득이 바뀜) → 새로 보정만 하고 모델은 그대로
  나쁜 날   : 다른 날 + Wi-Fi 몰아서 끊김 + 작업 중간에 슬리브가 미끄러짐 + 전원 험 증가

시스템마다: 보정(2초 쉼 + 3초 쥐기) → 학습 녹화 세션으로 학습 → 조립 세션에 실시간처럼 흘려서 채점.

실행 (저장소 루트에서)
  uv run python -m Hands_WRENCH.sim.check                       # 8명 × 5분, figma_v1·v2·v3
  uv run python -m Hands_WRENCH.sim.check --people 3 --minutes 3 --systems v2,v3
결과: 화면 표 + Hands_WRENCH/data/reports/sim_check_YYYYMMDD_HHMM.json / .md
"""

from __future__ import annotations

import argparse
import json
import os
import time
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Dict, List, Sequence, Tuple

from .actions import ACTIONS
from .scenarios import make_day, make_other_day
from .scoring import make_system, score, summarize

REPORT_DIR = Path(__file__).resolve().parents[1] / "data" / "reports"
CONDITIONS = (("same", "같은 날"), ("other", "다른 날(재착용)"), ("harsh", "나쁜 날(Wi-Fi·슬리브 밀림)"))
WRENCH_KINDS = [a for a, info in ACTIONS.items() if info.is_wrench]


def run_person(job: Tuple[int, float, Sequence[str], str, bool]) -> Dict:
    """한 사람: 세션 만들기 → 시스템마다 보정·학습·채점."""
    seed, minutes, systems, finger_set, dlpf = job
    t0 = time.perf_counter()
    day = make_day(seed, f"사람{seed}", test_minutes=minutes, finger_set=finger_set, dlpf=dlpf)
    other = make_other_day(day, seed + 1000, minutes, harsh=False, finger_set=finger_set, dlpf=dlpf)
    harsh = make_other_day(day, seed + 2000, minutes, harsh=True, finger_set=finger_set, dlpf=dlpf)
    sessions = {"same": (day.calib_rest, day.calib_grip, day.tests[0]), "other": other, "harsh": harsh}
    out: Dict = {"seed": seed, "results": {}, "train_s": day.train.seconds}
    for name in systems:
        sysm = make_system(name)
        sysm.calibrate(day.calib_rest, day.calib_grip)
        ds = sysm.dataset(day.train)
        sysm.train(ds)
        res = {"n_train": len(ds.y), "train_classes": dict(Counter(ds.y))}
        for cond, (rest, grip, sess) in sessions.items():
            sysm.calibrate(rest, grip)
            res[cond] = score(sess, sysm.run(sess))
        out["results"][name] = res
    out["elapsed_s"] = time.perf_counter() - t0
    return out


def _pct(x: float) -> str:
    return "  -  " if x != x else f"{x * 100:4.0f}%"


def _s(x: float) -> str:
    return "  -  " if x != x else f"{x:4.2f}s"


def format_report(per_person: List[Dict], systems: Sequence[str], minutes: float) -> Tuple[str, Dict]:
    lines: List[str] = []
    table: Dict = {}
    n = len(per_person)
    lines.append(f"# 현실 시뮬레이션 비교 — {n}명 × 조건 3개 × {minutes:g}분 조립 세션")
    lines.append("")
    lines.append("| 조건 | 시스템 | 렌치 감지 | 켜지기까지(중앙/90%) | 보조자 화면까지 | 켜져 있던 비율 | 중간 꺼짐/판 | 꺼지기까지 | 오탐/10분 |")
    lines.append("|---|---|---|---|---|---|---|---|---|")
    for cond, cond_ko in CONDITIONS:
        for name in systems:
            summ = summarize([p["results"][name][cond] for p in per_person])
            table.setdefault(cond, {})[name] = summ
            lines.append(
                f"| {cond_ko} | {name} | {_pct(summ['recall'])} ({int(round(summ['recall'] * summ['bouts'])) if summ['bouts'] else 0}/{summ['bouts']}) "
                f"| {_s(summ['latency_med_s'])} / {_s(summ['latency_p90_s'])} | {_s(summ['screen_latency_med_s'])} "
                f"| {_pct(summ['coverage'])} | {summ['dropouts_per_bout']:.2f} | {_s(summ['release_med_s'])} "
                f"| {summ['fa_per_10min']:.1f} ({summ['fa_count']}회) |"
            )
    lines.append("")
    lines.append("## 오탐 원인 (렌치가 아닌데 아이콘이 켜진 동작, 횟수)")
    for cond, cond_ko in CONDITIONS:
        for name in systems:
            fa = table[cond][name]["fa_by_action"]
            txt = ", ".join(f"{ACTIONS[a].name_ko if a in ACTIONS else a} {k}" for a, k in fa.most_common()) or "없음"
            lines.append(f"- {cond_ko} · {name}: {txt}")
    lines.append("")
    lines.append("## 렌치 종류별 감지 (감지/전체)")
    head = "| 조건 | 시스템 | " + " | ".join(ACTIONS[a].name_ko for a in WRENCH_KINDS) + " |"
    lines.append(head)
    lines.append("|" + "---|" * (2 + len(WRENCH_KINDS)))
    for cond, cond_ko in CONDITIONS:
        for name in systems:
            rba = table[cond][name]["recall_by_action"]
            cells = []
            for a in WRENCH_KINDS:
                det, tot = rba.get(a, (0, 0))
                cells.append(f"{det}/{tot}" if tot else "-")
            lines.append(f"| {cond_ko} | {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines), table


def _jsonable(o):
    if isinstance(o, Counter):
        return dict(o)
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    if isinstance(o, float) and o != o:
        return None
    return o


def main() -> None:
    ap = argparse.ArgumentParser(description="현실 시뮬레이터로 판단 시스템 비교")
    ap.add_argument("--people", type=int, default=8)
    ap.add_argument("--minutes", type=float, default=5.0)
    ap.add_argument("--systems", default="figma_v1,v2,v3")
    ap.add_argument("--seed", type=int, default=100)
    ap.add_argument("--fingers", default="TIMP", choices=("TIMP", "TIMR"), help="손끝 FSR 위치: 엄검중소 / 엄검중약")
    ap.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 4) - 2))
    ap.add_argument("--no-dlpf", action="store_true", help="IMU 내부 저역 필터를 끈 예전 펌웨어로 흉내")
    args = ap.parse_args()
    systems = [s.strip() for s in args.systems.split(",") if s.strip()]

    jobs = [(args.seed + i, args.minutes, systems, args.fingers, not args.no_dlpf) for i in range(args.people)]
    t0 = time.perf_counter()
    print(f"[시뮬 비교] {args.people}명 × 3조건 × {args.minutes:g}분, 시스템 {systems}, 병렬 {args.workers}")
    per_person: List[Dict] = []
    with ProcessPoolExecutor(max_workers=min(args.workers, len(jobs))) as ex:
        for res in ex.map(run_person, jobs):
            per_person.append(res)
            print(f"  사람{res['seed']} 완료 ({res['elapsed_s']:.0f}초)", flush=True)
    text, table = format_report(per_person, systems, args.minutes)
    print()
    print(text)
    print(f"\n총 {time.perf_counter() - t0:.0f}초")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d_%H%M")
    (REPORT_DIR / f"sim_check_{stamp}.md").write_text(text + "\n", encoding="utf-8")
    payload = {"args": vars(args), "summary": table, "per_person": per_person}
    (REPORT_DIR / f"sim_check_{stamp}.json").write_text(
        json.dumps(_jsonable(payload), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"저장: {REPORT_DIR / f'sim_check_{stamp}.md'}")


if __name__ == "__main__":
    main()
