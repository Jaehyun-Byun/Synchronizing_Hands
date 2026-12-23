"""STL 과 3MF 내보내기.  사용: python export.py <출력 폴더>
재료가 다른 부품은 판을 나눔: *_TPU.3mf (링, 받침, 칸막이, 패드), *_PLA.3mf (뚜껑, 시소판, 자)"""
import sys
from pathlib import Path
import numpy as np
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as c, design1 as d1, parts as p, ring2, extras   # noqa: E402

GAP = 9.0


def face(m):
    """바깥면을 바닥으로 눕힘 (뚜껑, 시소판)."""
    return m.rotate((0, 90, 0))


def rows(items, width=175.0):
    out, x, y, h = [], 0.0, 0.0, 0.0
    for n, m in items:
        b = m.bounding_box(); w, d = b[3] - b[0], b[4] - b[1]
        if x and x + w > width:
            x, y, h = 0.0, y + h + GAP, 0.0
        out.append((n, m, (x + w / 2, y + d / 2))); x += w + GAP; h = max(h, d)
    ext = [(q[2], q[1].bounding_box()) for q in out]
    x1 = max(q[0] + (b[3] - b[0]) / 2 for q, b in ext); y1 = max(q[1] + (b[4] - b[1]) / 2 for q, b in ext)
    return [(n, m, (a - x1 / 2 + 90, b - y1 / 2 + 90)) for n, m, (a, b) in out], (x1, y1)


def pieces():
    """파일 이름: (만드는 함수, 수량). 출력 방향으로 돌려 놓은 상태"""
    P = {"EMG받침": (p.tray(), 2), "EMG카트리지_캡용": (p.cartridge2(), 2), "전극칸막이": (p.mask().rotate((0, -90, 0)), 2),
         "스펀지뚜껑": (face(p.lid()), 2), "시소판": (face(p.rocker()), 2), "팔꿈치자": (extras.ruler(), 1), "링_V5수정": (d1.ring()[0], 1)}
    for s in ring2.SIZES:
        P[f"링_{s}"] = (ring2.ring(s), 1); P[f"맞춤패드_{s}"] = (extras.pad(s).rotate((180, 0, 0)), 1)
    return P


SET = {"1안_스펀지": (["EMG받침"], ["스펀지뚜껑"]), "2안_말랑한전극캡": (["EMG카트리지_캡용", "전극칸막이"], []), "3안_시소받침": (["EMG받침"], ["시소판"])}


def plan():
    """{폴더: {3MF 이름: [부품 이름...]}}"""
    out = {}
    for k, (tpu, pla) in SET.items():
        out[k] = {f"{k[:2]}_TPU": ["링_V5수정"] + tpu, **({f"{k[:2]}_PLA": pla} if pla else {})}
    for k, (tpu, pla) in SET.items():
        n = k[0] + "-2안"
        out[k.replace(k[:2], n, 1)] = {**{f"{n}_TPU_{s}": [f"링_{s}", f"맞춤패드_{s}"] + tpu for s in ring2.SIZES}, f"{n}_PLA": pla + ["팔꿈치자"]}
    return out


if __name__ == "__main__":
    out = Path(sys.argv[1]); P = pieces()
    for d, files in plan().items():
        (out / d / "STL").mkdir(parents=True, exist_ok=True)
        for f, names in files.items():
            it = [(f"{n} {i + 1}" if P[n][1] > 1 else n, P[n][0]) for n in names for i in range(P[n][1])]
            placed, ext = rows(it); c.save_3mf(placed, out / d / f"{f}.3mf")
            print(d, f, "판 %.0f x %.0f mm, 물체 %d, %.1f cm3" % (*ext, len(it), sum(m.volume() for _, m in it) / 1000))
        for n in sorted({n for v in files.values() for n in v}):
            t = c.save_stl(c.on_bed(P[n][0]), out / d / "STL" / f"{n}_{P[n][1]}개.stl"); assert t.is_watertight and t.body_count == 1, n
