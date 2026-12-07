# [실습 5 · 완성] 10Hz Random Forest + 5프레임(0.5초) 다수결 필터 -> 보조자 Pico GC9A01 실시간 출력
#
# 사전 준비:
#   1. 숙련자 Pico 2 W : uv run mpremote connect id:32B869F718D97AF9 run Feature_1/Wrench/pico/wrench_sender.py
#   2. 보조자 Pico WH  : uv run mpremote connect id:E6635C08CB332D2E run Feature_1/Wrench/pico/wrench_receiver.py
#   3. 노트북 (이 파일): uv run python Feature_1/Wrench/pc/step5_realtime_wrench.py

import pickle
import select
import socket
import statistics
import sys
import time
from collections import deque
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.features import FEATURE_NAMES, DualWindowBuffer, load_calibration
from common.protocol import (
    RESULT_MAGIC,
    RESULT_PORT,
    RESULT_STRUCT,
    SENSOR_PORT,
    STATE_IDLE,
    STATE_NAMES,
    STATE_WRENCH,
    now_ms,
    pack_result_packet,
    parse_sensor_packet,
    start_finder,
)

CALIB_PATH = ROOT / "data" / "calib.json"
MODEL_PATH = ROOT / "data" / "rf_wrench.pkl"

JUDGE_EVERY = 5           # 50Hz 패킷 5개 = 10Hz (0.1초마다 추론)
WRENCH_PROB_TH = 0.60     # Figma 수식 (4): P_RF(WRENCH) >= 0.60
VOTE_WINDOW = 5           # 최근 5프레임 (0.5초)
VOTE_MIN_PASS = 3         # 5프레임 중 3회 이상 통과 시 확정

try:
    import numpy as np
except ImportError:
    print("numpy와 scikit-learn이 필요합니다: uv add numpy scikit-learn")
    sys.exit(1)


def main():
    if not MODEL_PATH.exists():
        print(f"학습된 모델이 없습니다: {MODEL_PATH}")
        print("먼저 step3_collect_data.py -> step4_train_rf.py를 완료하세요.")
        return

    with MODEL_PATH.open("rb") as fp:
        payload = pickle.load(fp)
    model = payload["model"]
    classes = list(model.classes_)
    if "WRENCH" not in classes:
        print("모델에 'WRENCH' 클래스가 없습니다. step3에서 [2] WRENCH 데이터를 수집하세요.")
        return
    wrench_idx = classes.index("WRENCH")

    calib = load_calibration(CALIB_PATH)
    buf = DualWindowBuffer(calib)
    votes = deque(maxlen=VOTE_WINDOW)

    start_finder()
    sens = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sens.bind(("0.0.0.0", SENSOR_PORT))
    res = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    res.bind(("0.0.0.0", RESULT_PORT))

    print("=" * 82)
    print(f"[실습 5 · 완성] 실시간 렌치돌리기 추론 서버 시작 (센서:{SENSOR_PORT}, 수신기:{RESULT_PORT})")
    print(f"  모델 검증 정확도: {payload.get('val_accuracy', 0.0) * 100:.1f}% | 기준: P_RF >= {WRENCH_PROB_TH} & {VOTE_MIN_PASS}/{VOTE_WINDOW} 다수결")
    print("=" * 82)

    receiver = None
    got = 0
    rtts = []
    current_state = STATE_IDLE
    last_prob = 0.0
    last_pred_cls = "IDLE"
    last_print = time.perf_counter()

    try:
        while True:
            ready, _, _ = select.select([sens, res], [], [], 0.2)

            # 1. 숙련자 Pico 16ch 패킷 수신 & 10Hz 추론
            if sens in ready:
                data, _ = sens.recvfrom(2048)
                try:
                    _, _, e1, e2, frames = parse_sensor_packet(data)
                except ValueError:
                    continue
                buf.push(e1, e2, frames)
                got += 1

                if buf.ready and got % JUDGE_EVERY == 0:
                    vec = np.asarray([buf.extract_vector()], dtype=np.float32)
                    probs = model.predict_proba(vec)[0]
                    last_prob = float(probs[wrench_idx])
                    last_pred_cls = str(classes[int(np.argmax(probs))])

                    passed = 1 if last_prob >= WRENCH_PROB_TH else 0
                    votes.append(passed)
                    current_state = STATE_WRENCH if sum(votes) >= VOTE_MIN_PASS else STATE_IDLE

                    if receiver is not None:
                        pkt = pack_result_packet(
                            state=current_state,
                            prob_pct=int(round(last_prob * 100)),
                            ring=1 if current_state == STATE_WRENCH else 0,
                        )
                        res.sendto(pkt, receiver)

            # 2. 보조자 Pico 등록('HELLO') 및 메아리 RTT 계산
            if res in ready:
                data, addr = res.recvfrom(64)
                if data == b"HELLO":
                    if receiver != addr:
                        print(f"\n보조자 Pico 연결됨: {addr[0]}")
                    receiver = addr
                elif len(data) == RESULT_STRUCT.size and data[:2] == RESULT_MAGIC:
                    t_sent = RESULT_STRUCT.unpack(data)[5]
                    rtts.append((now_ms() - t_sent) & 0xFFFFFFFF)

            # 3. 0.25초마다 상태 출력
            now = time.perf_counter()
            if buf.ready and now - last_print >= 0.25:
                last_print = now
                vote_str = "".join("✓" if v else "✗" for v in votes).ljust(VOTE_WINDOW, ".")
                rtt_str = f"RTT {statistics.median(rtts):.0f}ms" if rtts else ("보조자 대기 중" if not receiver else "RTT -")
                rtts.clear()
                print(
                    f"P_RF(WRENCH)={last_prob:.2f} (top:{last_pred_cls:10s}) | "
                    f"투표 [{vote_str}] {sum(votes)}/{VOTE_WINDOW} => {STATE_NAMES[current_state]:18s} | {rtt_str}"
                )
    except KeyboardInterrupt:
        print("\n실시간 추론 종료")
    finally:
        sens.close()
        res.close()


if __name__ == "__main__":
    main()
