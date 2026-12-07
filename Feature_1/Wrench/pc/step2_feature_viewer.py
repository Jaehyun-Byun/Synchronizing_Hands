# [실습 2] 이중 윈도우(0.2초 파지 + 1.0초 회전) 핵심 단서 실시간 확인 + 규칙 프로토타입 체험
#
# 목적: 머신러닝 학습 전에 우리가 설계한 수식 (1)~(3)이 실제 손 동작에서 어떻게 반응하는지 눈으로 확인한다.
#   - 렌치 돌리기     -> N_tip >= 2, F_grip ↑, E_rot ↑, ZC_ω >= 2, Θ ↑  => WRENCH!
#   - 쥐기만 하기     -> N_tip >= 2, F_grip ↑, E_rot ≈ 0, ZC_ω = 0      => 정적 파지
#   - 빈손 흔들기     -> N_tip = 0,  F_grip ≈ 0, E_rot ↑, ZC_ω >= 2     => 빈손 흔듦
#
# 실행 (프로젝트 루트에서):
#   uv run python Feature_1/Wrench/pc/step2_feature_viewer.py

import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.features import DualWindowBuffer, load_calibration, rule_preview_wrench
from common.protocol import SENSOR_PORT, parse_sensor_packet, start_finder

CALIB_PATH = ROOT / "data" / "calib.json"
JUDGE_EVERY = 5  # 50Hz 패킷 5개마다 = 10Hz (0.1초)


def main():
    calib = load_calibration(CALIB_PATH)
    if not CALIB_PATH.exists():
        print("※ 주의: calib.json이 없어 기본값을 사용합니다. 정확한 확인을 위해 step1을 먼저 권장합니다.")

    start_finder()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", SENSOR_PORT))
    sock.settimeout(1.0)

    buf = DualWindowBuffer(calib)
    print("=" * 84)
    print("[실습 2] 이중 윈도우 특징 실시간 뷰어 (10 Hz) — 4가지 상황을 직접 해 보세요!")
    print("  ① 가만히 쉬기  ② 렌치 쥐고 안 돌리기  ③ 빈손으로 손목 흔들기  ④ 실제 렌치 돌리기")
    print("=" * 84)

    got = 0
    try:
        while True:
            try:
                data, _ = sock.recvfrom(2048)
                _, _, e1, e2, frames = parse_sensor_packet(data)
            except (OSError, ValueError):
                continue
            buf.push(e1, e2, frames)
            got += 1
            if buf.ready and got % JUDGE_EVERY == 0:
                f = buf.extract()
                is_wrench, tag = rule_preview_wrench(f)
                mark = "★" if is_wrench else " "
                print(
                    f"{mark} N_tip={int(f['n_tip'])} F_grip={f['f_grip']:.2f} (C_tip={f['c_tip']:.2f}) | "
                    f"E_rot={f['e_rot']:.2f} ZC_w={int(f['zc_omega']):2d} Theta={f['theta_deg']:5.1f}deg | "
                    f"=> {tag}"
                )
    except KeyboardInterrupt:
        print("\n실습 2 종료. 다음 단계: step3_collect_data.py (4가지 상황 데이터 수집)")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
