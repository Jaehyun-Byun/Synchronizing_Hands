"""세 안의 STL 과 3MF 를 만듭니다.

준비: pip install manifold3d trimesh numpy scipy
사용: python export.py <출력 폴더>      (폴더가 없으면 만듦)
치수: common.py 맨 위 "실물 치수"를 고친 뒤 다시 실행. 1안은 두 폴더 위의
      "Arm Band and Wrist Band.3mf"(V5 링)를 읽어서 고칩니다.
"""
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import common as c, design1 as d1, design2 as d2, design3 as d3, m3mf   # noqa: E402

GAP = 9.0


def flat(m):
    """조임판: 납작하게 눕힘 (x -> 위)."""
    return m.rotate((0, -90, 0))


def rows(items, width=175.0):
    """큰 것부터 줄지어 놓음 (180 mm 판에도 들어가게). -> [(이름, m, (x, y))]"""
    out, x, y, h = [], 0.0, 0.0, 0.0
    for n, m in items:
        b = m.bounding_box(); w, d = b[3] - b[0], b[4] - b[1]
        if x and x + w > width:
            x, y, h = 0.0, y + h + GAP, 0.0
        out.append((n, m, (x + w / 2, y + d / 2)))
        x += w + GAP; h = max(h, d)
    P = np.array([q[2] for q in out])
    ext = [(q[2][0], q[2][1], q[1].bounding_box()) for q in out]
    x1 = max(px + (b[3] - b[0]) / 2 for px, py, b in ext); y1 = max(py + (b[4] - b[1]) / 2 for px, py, b in ext)
    return [(n, m, (px - x1 / 2 + 90, py - y1 / 2 + 90)) for n, m, (px, py) in out], (x1, y1)


def actuators():
    t = m3mf.load(d1.SRC)
    return [(f"FSR 누름판 {i} (기존 그대로)", c.from_trimesh(t[k][1])) for i, k in zip((1, 2, 3, 4), (5, 4, 3, 2))]


def build():
    ring, _ = d1.ring()
    k = d1.cartridge()
    act = actuators()
    return {
        "1안_조금개선": [("1안 링 (V5 수정)", ring), ("1안 EMG 카트리지 A", k), ("1안 EMG 카트리지 B", k)],
        # 괄호 안 번호 = 설명서 그림의 번호
        "2안_탄성끈": [("2안 EMG 포드 (1번)", d2.emg_pod()), ("2안 EMG 포드 (4번)", d2.emg_pod()),
                    ("2안 FSR+IMU 포드 (2번)", d2.fsr_pod(True)), ("2안 FSR 포드 (3번)", d2.fsr_pod()),
                    ("2안 FSR 포드 (5번)", d2.fsr_pod()), ("2안 FSR 포드 (7번)", d2.fsr_pod()),
                    ("2안 조임판 (6번)", flat(d2.tension_plate()))] + act,
        "3안_시계형": [("3안 EMG 포드 (1번)", d3.emg_pod()), ("3안 EMG 포드 (4번)", d3.emg_pod()),
                    ("3안 FSR+IMU 포드 (2번)", d3.fsr_pod(True)), ("3안 FSR 포드 (3번)", d3.fsr_pod()),
                    ("3안 FSR 포드 (5번)", d3.fsr_pod()), ("3안 FSR 포드 (6번)", d3.fsr_pod())] + act,
    }


STL = {   # 파일 이름: (안, 물체 이름, 수량)
    "1안_조금개선": [("1안_링_1개", "1안 링 (V5 수정)"), ("1안_EMG카트리지_2개", "1안 EMG 카트리지 A")],
    "2안_탄성끈": [("2안_EMG포드_2개", "2안 EMG 포드 (1번)"), ("2안_FSR포드_3개", "2안 FSR 포드 (3번)"),
                ("2안_FSR+IMU포드_1개", "2안 FSR+IMU 포드 (2번)"), ("2안_조임판_1개", "2안 조임판 (6번)"), ("기존_FSR누름판_4개", "FSR 누름판 1 (기존 그대로)")],
    "3안_시계형": [("3안_EMG포드_2개", "3안 EMG 포드 (1번)"), ("3안_FSR포드_3개", "3안 FSR 포드 (3번)"), ("3안_FSR+IMU포드_1개", "3안 FSR+IMU 포드 (2번)"),
                ("기존_FSR누름판_4개", "FSR 누름판 1 (기존 그대로)")],
}

if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("사용: python export.py <출력 폴더>")
    out = Path(sys.argv[1])
    for plan, items in build().items():
        d = out / plan
        (d / "STL").mkdir(parents=True, exist_ok=True)
        placed, ext = rows(items)
        c.save_3mf(placed, d / f"{plan}_전체.3mf")
        by = dict(items)
        for f, n in STL[plan]:
            t = c.save_stl(c.on_bed(by[n]), d / "STL" / f"{f}.stl")
            assert t.is_watertight and t.body_count == 1, f
        print(plan, "판 크기 %.0f x %.0f mm" % ext, "물체", len(items), "부피 합 %.1f cm3" % (sum(m.volume() for _, m in items) / 1000))
