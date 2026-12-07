# IMU 전용 중계기 (노트북 실행)
# 숙련자 Pico(imu_sender.py)의 IMU Z축 가속도를 받아 정방향(UP)/뒤집힘(DOWN)을 판단하고
# 보조자 Pico(imu_receiver.py)로 보낸다. (FSR OK 기능과 완전히 분리된 IMU 전용 테스트)
#
# 실행 (프로젝트 폴더에서):
#   uv run python pico_modulue_test/imu_relay.py

import select
import socket
import struct
import threading
import time

SENSOR_PORT = 6000
RESULT_PORT = 6001
FIND_PORT = 6002

IMU_PKT = struct.Struct("<2shhh")  # 'IM', ax, ay, az
ONE_G = 8192.0                     # ±4g 설정에서 1g = 8192
AXIS = 2                           # 0=x, 1=y, 2=z (보드를 눕혀 뒤집을 때 z축)
INVERT = False                     # 위/아래가 반대로 나오면 True로 변경
FLIP_G = 0.5                       # +0.5g 초과 = 정방향(위), -0.5g 미만 = 뒤집힘(아래)

LABELS = {b"UP": "정방향 -> 위 화살표", b"DOWN": "뒤집힘 -> 아래 화살표", None: "대기 중"}


def start_finder():
    """Pico의 wifi.find_pc() 브로드캐스트('SH?')에 'SH!'로 응답"""
    def _loop():
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind(("0.0.0.0", FIND_PORT))
        while True:
            data, addr = s.recvfrom(16)
            if data == b"SH?":
                s.sendto(b"SH!", addr)

    threading.Thread(target=_loop, daemon=True).start()


def main():
    start_finder()

    sens = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sens.bind(("0.0.0.0", SENSOR_PORT))
    res = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    res.bind(("0.0.0.0", RESULT_PORT))

    print(f"IMU 중계기 실행 중... (송신 {SENSOR_PORT} / 수신 {RESULT_PORT}, 종료: Ctrl+C)")

    receiver = None
    state = None
    latest_g = (0.0, 0.0, 0.0)
    got = 0
    last_send = 0.0
    last_log = time.time()

    try:
        while True:
            ready, _, _ = select.select([sens, res], [], [], 0.2)

            if res in ready:
                data, addr = res.recvfrom(64)
                if data == b"HELLO":
                    if receiver != addr:
                        print(f"보조자 Pico 연결됨: {addr[0]}")
                    receiver = addr
                    if state is not None:
                        res.sendto(state, receiver)
                        last_send = time.time()

            if sens in ready:
                data, _ = sens.recvfrom(64)
                if len(data) == IMU_PKT.size and data[:2] == b"IM":
                    _, ax, ay, az = IMU_PKT.unpack(data)
                    latest_g = (ax / ONE_G, ay / ONE_G, az / ONE_G)
                    got += 1

                    g = latest_g[AXIS]
                    if INVERT:
                        g = -g

                    new_state = state
                    if g > FLIP_G:
                        new_state = b"UP"
                    elif g < -FLIP_G:
                        new_state = b"DOWN"

                    now = time.time()
                    if new_state != state:
                        state = new_state
                        print(f"[전환] IMU z={latest_g[2]:+.2f}g -> {LABELS[state]}")
                        if receiver and state is not None:
                            res.sendto(state, receiver)
                            last_send = now
                    elif receiver and state is not None and now - last_send >= 0.5:
                        res.sendto(state, receiver)
                        last_send = now

            if time.time() - last_log >= 1.0:
                last_log = time.time()
                gx, gy, gz = latest_g
                rc = receiver[0] if receiver else "아직 없음"
                print(
                    f"수신 {got}회 | IMU x={gx:+.2f}g y={gy:+.2f}g z={gz:+.2f}g"
                    f" | {LABELS[state]} | 보조자 Pico: {rc}"
                )
    except KeyboardInterrupt:
        print("\n끝")
    finally:
        sens.close()
        res.close()


if __name__ == "__main__":
    main()
