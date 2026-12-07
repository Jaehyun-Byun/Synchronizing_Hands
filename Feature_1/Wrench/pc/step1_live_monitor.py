# [실습 1] 16채널 Wi-Fi 실시간 수신 + 5초 개인 캘리브레이션 -> data/calib.json 저장
#
# 사전 준비: 숙련자 Pico에서 wrench_sender.py 실행
# 실행 (프로젝트 루트에서):
#   uv run python Feature_1/Wrench/pc/step1_live_monitor.py

import math
import socket
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.features import DualWindowBuffer, load_calibration, save_calibration
from common.protocol import SENSOR_PORT, parse_sensor_packet, start_finder

CALIB_PATH = ROOT / "data" / "calib.json"


def collect_for(sock: socket.socket, seconds: float, label: str):
    print(f"\n>>> [{label}] {seconds:.1f}초간 측정 시작...")
    emg1_all, emg2_all = [], []
    fmg_all, tip_all, gyro_all = [], [], []
    t_end = time.perf_counter() + seconds
    while time.perf_counter() < t_end:
        try:
            data, _ = sock.recvfrom(2048)
            _, _, e1, e2, frames = parse_sensor_packet(data)
        except (OSError, ValueError):
            continue
        emg1_all.extend(e1)
        emg2_all.extend(e2)
        for fr in frames:
            fmg_all.append(fr["fmg"])
            tip_all.append(fr["tip"])
            gyro_all.append(fr["gyro_dps"])
    if not emg1_all or not fmg_all:
        raise RuntimeError("센서 패킷이 들어오지 않았습니다. 숙련자 Pico의 wrench_sender.py를 확인하세요.")
    print(f"    완료! (EMG {len(emg1_all)}샘플, Slow {len(fmg_all)}프레임 수집)")
    return emg1_all, emg2_all, fmg_all, tip_all, gyro_all


def run_calibration(sock: socket.socket) -> dict:
    print("\n" + "=" * 68)
    print("  [5초 개인 캘리브레이션]")
    print("  1단계 (2초): 손과 팔에 힘을 완전히 빼고 가만히 둡니다 (= 0.0 기준)")
    print("  2단계 (3초): 렌치(또는 주먹)를 엄·검·중·소 손끝까지 고르게 꽉 쥡니다 (= 1.0 기준)")
    print("=" * 68)
    input("힘을 빼고 준비되면 Enter를 누르세요... ")
    r_e1, r_e2, r_fmg, r_tip, r_gyro = collect_for(sock, 2.0, "1단계: 힘 빼기 (휴식)")

    dc1 = sum(r_e1) / len(r_e1)
    dc2 = sum(r_e2) / len(r_e2)
    emg_rest = [
        math.sqrt(sum((v - dc1) ** 2 for v in r_e1) / len(r_e1)),
        math.sqrt(sum((v - dc2) ** 2 for v in r_e2) / len(r_e2)),
    ]
    fmg_rest = [sum(fr[ch] for fr in r_fmg) / len(r_fmg) for ch in range(4)]
    tip_rest = [sum(fr[ch] for fr in r_tip) / len(r_tip) for ch in range(4)]
    gyro_bias = [sum(g[ax] for g in r_gyro) / len(r_gyro) for ax in range(3)]

    input("\n이제 4손가락 끝까지 고르게 꽉 쥘 준비가 되면 Enter를 누르세요... ")
    g_e1, g_e2, g_fmg, g_tip, _ = collect_for(sock, 3.0, "2단계: 기준 악력 (꽉 쥐기)")

    emg_grip = [
        max(emg_rest[0] + 40.0, math.sqrt(sum((v - dc1) ** 2 for v in g_e1) / len(g_e1))),
        max(emg_rest[1] + 40.0, math.sqrt(sum((v - dc2) ** 2 for v in g_e2) / len(g_e2))),
    ]
    # 상위 90% 값을 기준 악력으로 잡아 일시적 튐에 강건하게 만듦
    def p90(vals):
        s = sorted(vals)
        return s[int(len(s) * 0.90)]

    fmg_grip = [max(fmg_rest[ch] + 50.0, p90([fr[ch] for fr in g_fmg])) for ch in range(4)]
    tip_grip = [max(tip_rest[ch] + 50.0, p90([fr[ch] for fr in g_tip])) for ch in range(4)]

    calib = {
        "emg_dc": [round(dc1, 2), round(dc2, 2)],
        "emg_rest": [round(x, 2) for x in emg_rest],
        "emg_grip": [round(x, 2) for x in emg_grip],
        "fmg_rest": [round(x, 2) for x in fmg_rest],
        "fmg_grip": [round(x, 2) for x in fmg_grip],
        "tip_rest": [round(x, 2) for x in tip_rest],
        "tip_grip": [round(x, 2) for x in tip_grip],
        "gyro_bias": [round(x, 3) for x in gyro_bias],
    }
    save_calibration(CALIB_PATH, calib)
    print(f"\n캘리브레이션 저장 완료 -> {CALIB_PATH}")
    return calib


def main():
    start_finder()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", SENSOR_PORT))
    sock.settimeout(1.0)
    print(f"[실습 1] 숙련자 Pico 패킷 대기 중 (UDP {SENSOR_PORT})...")

    # 첫 패킷 수신 확인
    while True:
        try:
            data, addr = sock.recvfrom(2048)
            parse_sensor_packet(data)
            print(f"숙련자 Pico 연결됨: {addr[0]}")
            break
        except (OSError, ValueError):
            continue

    if CALIB_PATH.exists():
        ans = input(f"기존 보정 파일({CALIB_PATH.name})이 있습니다. 다시 보정할까요? [Y/n]: ").strip().lower()
        calib = load_calibration(CALIB_PATH) if ans == "n" else run_calibration(sock)
    else:
        calib = run_calibration(sock)

    buf = DualWindowBuffer(calib)
    print("\n실시간 정규화 모니터 시작 (0.00=휴식 ~ 1.00=기준 악력). Ctrl+C로 종료\n")
    got, last_print = 0, time.perf_counter()
    try:
        while True:
            try:
                data, _ = sock.recvfrom(2048)
                seq, _, e1, e2, frames = parse_sensor_packet(data)
            except (OSError, ValueError):
                continue
            buf.push(e1, e2, frames)
            got += 1
            now = time.perf_counter()
            if buf.ready and now - last_print >= 0.2:
                last_print = now
                f = buf.extract()
                print(
                    f"pkt={got:5d} | "
                    f"EMG[{f['emg1_rms']:.2f},{f['emg2_rms']:.2f}] | "
                    f"FMG_avg={f['fmg_mean']:.2f} | "
                    f"TIP(T:{f['tip_T']:.2f} I:{f['tip_I']:.2f} M:{f['tip_M']:.2f} P:{f['tip_P']:.2f}) | "
                    f"GYRO={f['gyro_rms']:5.1f}dps"
                )
    except KeyboardInterrupt:
        print("\n실습 1 종료. 다음 단계: step2_feature_viewer.py")
    finally:
        sock.close()


if __name__ == "__main__":
    main()
