# [실습 3] 4가지 상황 학습 데이터 수집 -> data/dataset.csv 저장
#
# Figma '01-B' 2x2 표의 4가지 상황을 키보드 숫자키로 전환하며 각 30~60초씩 녹화한다:
#   [1] IDLE        : 가만히 쉬기 / 자연스럽게 손 내려두기
#   [2] WRENCH      : 실제 렌치(또는 공구) 쥐고 앞뒤로 반복 돌리기
#   [3] GRIP_STILL  : 렌치·부품을 꽉 쥐거나 누르고만 있기 (회전 없음)
#   [4] WAVE_EMPTY  : 빈손으로 팔·손목 흔들기 / 공구 없이 움직이기
#   [0] 또는 Space  : 일시정지 (자세 바꾸는 구간은 녹화하지 않음!)
#   [q]             : 저장 후 종료
#
# 중요: 한 번 녹화를 시작해 멈출 때까지 같은 block_id가 붙는다.
#       Step 4에서 block_id 단위로 학습/검증을 분리해 슬라이딩 윈도우 누수(Data Leakage)를 막는다!
#
# 실행 (프로젝트 루트에서):
#   uv run python Feature_1/Wrench/pc/step3_collect_data.py

import csv
import msvcrt
import socket
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.features import FEATURE_NAMES, DualWindowBuffer, load_calibration
from common.protocol import SENSOR_PORT, parse_sensor_packet, start_finder

CALIB_PATH = ROOT / "data" / "calib.json"
CSV_PATH = ROOT / "data" / "dataset.csv"
JUDGE_EVERY = 5  # 10 Hz (0.1초마다 1행 저장)

KEY_TO_LABEL = {
    "1": "IDLE",
    "2": "WRENCH",
    "3": "GRIP_STILL",
    "4": "WAVE_EMPTY",
}


def load_existing_counts(path: Path) -> tuple[Counter, int]:
    counts = Counter()
    max_block = 0
    if not path.exists():
        return counts, 0
    with path.open("r", encoding="utf-8", newline="") as fp:
        reader = csv.DictReader(fp)
        for row in reader:
            counts[row["label"]] += 1
            try:
                max_block = max(max_block, int(row["block_id"]))
            except (KeyError, ValueError):
                pass
    return counts, max_block


def main():
    if not CALIB_PATH.exists():
        print("먼저 step1_live_monitor.py를 실행해 5초 캘리브레이션(data/calib.json)을 완료하세요.")
        return

    calib = load_calibration(CALIB_PATH)
    counts, block_id = load_existing_counts(CSV_PATH)
    CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    need_header = not CSV_PATH.exists()

    start_finder()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", SENSOR_PORT))
    sock.settimeout(0.05)

    buf = DualWindowBuffer(calib)
    current_label = None
    got = 0
    last_status = 0.0

    print("=" * 78)
    print("[실습 3] Random Forest 학습용 데이터 수집기 (10 Hz)")
    print("  [1] IDLE(휴식)   [2] WRENCH(렌치돌리기)   [3] GRIP_STILL(쥐기만)   [4] WAVE_EMPTY(빈손 흔듦)")
    print("  [0 / Space] 일시정지   [q] 종료   ※ 각 클래스당 최소 300개(30초), 2~3번 끊어서 수집 권장!")
    print("  현재 누적 샘플:", dict(counts) if counts else "없음 (새 파일 생성)")
    print("=" * 78)

    with CSV_PATH.open("a", encoding="utf-8", newline="") as fp:
        writer = csv.writer(fp)
        if need_header:
            writer.writerow(["timestamp", "block_id", "label"] + FEATURE_NAMES)

        try:
            while True:
                # 1. Windows 콘솔 키 입력 체크 (논블로킹)
                if msvcrt.kbhit():
                    ch = msvcrt.getwch().lower()
                    if ch == "q":
                        break
                    elif ch in ("0", " "):
                        if current_label is not None:
                            print(f"\n[일시정지] 직전 라벨={current_label} | 누적={dict(counts)}")
                        current_label = None
                    elif ch in KEY_TO_LABEL:
                        new_label = KEY_TO_LABEL[ch]
                        if new_label != current_label:
                            block_id += 1
                            current_label = new_label
                            print(f"\n>>> 녹화 시작 [block={block_id}] 라벨: {current_label}")

                # 2. 센서 패킷 수신
                try:
                    data, _ = sock.recvfrom(2048)
                    _, _, e1, e2, frames = parse_sensor_packet(data)
                except (OSError, ValueError):
                    continue

                buf.push(e1, e2, frames)
                got += 1

                # 3. 10 Hz 특징 추출 및 CSV 기록
                if buf.ready and got % JUDGE_EVERY == 0:
                    f = buf.extract()
                    if current_label is not None:
                        row = [f"{time.time():.3f}", block_id, current_label] + [
                            round(f[k], 5) for k in FEATURE_NAMES
                        ]
                        writer.writerow(row)
                        fp.flush()
                        counts[current_label] += 1

                    now = time.perf_counter()
                    if now - last_status >= 0.4:
                        last_status = now
                        st = f"REC:{current_label:10s}" if current_label else "PAUSE         "
                        summary = " ".join(f"{k}:{counts[k]}" for k in ("IDLE", "WRENCH", "GRIP_STILL", "WAVE_EMPTY"))
                        print(
                            f"\r[{st}] {summary} | "
                            f"N_tip={int(f['n_tip'])} F={f['f_grip']:.2f} E_rot={f['e_rot']:.2f} ZC={int(f['zc_omega']):2d}  ",
                            end="", flush=True,
                        )
        except KeyboardInterrupt:
            pass
        finally:
            sock.close()

    print(f"\n\n저장 완료 -> {CSV_PATH}")
    print("최종 샘플 수:", dict(counts))
    print("다음 단계: uv run python Feature_1/Wrench/pc/step4_train_rf.py")


if __name__ == "__main__":
    main()
