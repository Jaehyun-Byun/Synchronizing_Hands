# [실습 4] Random Forest (100트리) 학습 + 정직한 블록 분리 검증 + LDA 비교 -> data/rf_wrench.pkl
#
# 필요 패키지 (최초 1회):
#   uv add numpy scikit-learn
#
# 실행 (프로젝트 루트에서):
#   uv run python Feature_1/Wrench/pc/step4_train_rf.py

import csv
import pickle
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from common.features import FEATURE_NAMES

CSV_PATH = ROOT / "data" / "dataset.csv"
MODEL_PATH = ROOT / "data" / "rf_wrench.pkl"

try:
    import numpy as np
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.metrics import classification_report, confusion_matrix
except ImportError:
    print("numpy와 scikit-learn이 필요합니다. 프로젝트 루트에서 아래 명령어를 실행하세요:")
    print("  uv add numpy scikit-learn")
    sys.exit(1)


def load_dataset(path: Path):
    X, y, blocks = [], [], []
    with path.open("r", encoding="utf-8", newline="") as fp:
        for row in csv.DictReader(fp):
            X.append([float(row[k]) for k in FEATURE_NAMES])
            y.append(row["label"])
            blocks.append(int(row["block_id"]))
    return np.asarray(X, dtype=np.float32), np.asarray(y), np.asarray(blocks)


def temporal_block_split(X, y, blocks, test_ratio=0.30, guard_frames=10):
    """슬라이딩 윈도우(1.0초) 겹침 누수 방지:
    - 클래스별 블록이 2개 이상이면 뒤쪽 블록을 테스트로 분리
    - 블록이 1개뿐이면 시간순 70% 학습 / 1초(10프레임) 공백 / 뒤쪽 30% 테스트로 분리
    """
    train_idx, test_idx = [], []
    by_label = defaultdict(list)
    for idx, lbl in enumerate(y):
        by_label[lbl].append(idx)

    for lbl, indices in by_label.items():
        unique_blocks = sorted(set(int(blocks[i]) for i in indices))
        if len(unique_blocks) >= 2:
            n_test_blocks = max(1, round(len(unique_blocks) * test_ratio))
            test_b = set(unique_blocks[-n_test_blocks:])
            for i in indices:
                if int(blocks[i]) in test_b:
                    test_idx.append(i)
                else:
                    train_idx.append(i)
        else:
            n = len(indices)
            cut = int(n * (1.0 - test_ratio))
            train_idx.extend(indices[:max(1, cut - guard_frames)])
            test_idx.extend(indices[min(n - 1, cut):])

    return np.array(train_idx), np.array(test_idx)


def main():
    if not CSV_PATH.exists():
        print(f"데이터 파일이 없습니다: {CSV_PATH}")
        print("먼저 step3_collect_data.py로 4가지 상황 데이터를 수집하세요.")
        return

    X, y, blocks = load_dataset(CSV_PATH)
    print("=" * 74)
    print(f"[실습 4] 데이터 로드 완료: 총 {len(y)}샘플 | 클래스별 분포: {dict(Counter(y))}")
    if "WRENCH" not in set(y) or len(set(y)) < 2:
        print("최소 WRENCH와 IDLE 등 2개 이상 클래스가 필요합니다.")
        return

    tr, te = temporal_block_split(X, y, blocks)
    print(f"  시간/블록 분리 검증 (슬라이딩 윈도우 누수 차단): 학습 {len(tr)}개 / 검증 {len(te)}개")
    print("=" * 74)

    # 1. Random Forest (100그루) 학습
    rf = RandomForestClassifier(
        n_estimators=100,
        max_depth=10,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    rf.fit(X[tr], y[tr])
    rf_pred = rf.predict(X[te])
    rf_acc = float(np.mean(rf_pred == y[te]))

    # 2. 비교용 LDA (우리의 Rationale 검증: RF vs LDA)
    lda = LinearDiscriminantAnalysis()
    try:
        lda.fit(X[tr], y[tr])
        lda_acc = float(np.mean(lda.predict(X[te]) == y[te]))
    except Exception:
        lda_acc = float("nan")

    print(f"\n[모델 정확도 비교 (검증 세트)]")
    print(f"  ★ Random Forest (100트리) : {rf_acc * 100:5.1f}%")
    print(f"    비교군 LDA (선형 경계)   : {lda_acc * 100:5.1f}%")

    labels = sorted(set(y))
    print("\n[Random Forest 상세 성적표]")
    print(classification_report(y[te], rf_pred, labels=labels, digits=3, zero_division=0))

    print("[혼동 행렬 (행=실제, 열=예측)]")
    cm = confusion_matrix(y[te], rf_pred, labels=labels)
    header = "            " + " ".join(f"{lb[:8]:>9s}" for lb in labels)
    print(header)
    for lb, row in zip(labels, cm):
        print(f"{lb[:10]:>10s}  " + " ".join(f"{v:9d}" for v in row))

    # 3. 어떤 센서가 가장 중요했는가? (Feature Importance)
    print("\n[센서별 기여도 Top 10 (Feature Importance)]")
    imp = sorted(zip(FEATURE_NAMES, rf.feature_importances_), key=lambda kv: kv[1], reverse=True)
    for name, score in imp[:10]:
        bar = "█" * int(score * 45)
        print(f"  {name:14s}  {score * 100:5.1f}%  {bar}")

    # 4. 전체 데이터로 최종 모델 재학습 후 저장 (실시간 추론용)
    rf_final = RandomForestClassifier(
        n_estimators=100,
        max_depth=10,
        min_samples_leaf=3,
        class_weight="balanced",
        random_state=42,
        n_jobs=-1,
    )
    rf_final.fit(X, y)

    payload = {
        "model": rf_final,
        "feature_names": list(FEATURE_NAMES),
        "classes": list(rf_final.classes_),
        "val_accuracy": rf_acc,
        "lda_accuracy": lda_acc,
    }
    MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with MODEL_PATH.open("wb") as fp:
        pickle.dump(payload, fp)

    print(f"\n최종 모델 저장 완료 -> {MODEL_PATH}")
    print("다음 단계: 보조자 Pico에 wrench_receiver.py 실행 후 step5_realtime_wrench.py 실행!")


if __name__ == "__main__":
    main()
