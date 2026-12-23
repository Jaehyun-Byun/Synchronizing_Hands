"""Random Forest 학습·평가·저장.

평가는 "녹화 블록" 단위로 나눈다. 1.5초 창이 0.1초씩 밀리므로 이웃 프레임은 거의 같은 데이터다.
프레임을 무작위로 섞어 나누면 시험 문제를 미리 본 셈이 되어 점수가 부풀려진다.
"""

from __future__ import annotations

import pickle
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import confusion_matrix, precision_recall_fscore_support

from ..config import FEATURE_NAMES, ModelConfig


class _OldNameUnpickler(pickle.Unpickler):
    """예전 이름(Hands_WRENCH, hands, main)으로 저장한 모델도 읽게, 패키지 이름을 app 으로 바꿔 읽는다."""

    def find_class(self, module, name):
        for old in ("Hands_WRENCH", "hands", "main"):
            if module == old or module.startswith(old + "."):
                module = "app" + module[len(old):]
                break
        return super().find_class(module, name)


@dataclass
class EvaluationReport:
    n_train: int
    n_test: int
    rf_accuracy: float
    lda_accuracy: float
    wrench_precision: float
    wrench_recall: float
    wrench_f1: float
    false_alarms_per_min: float       # 프레임 단위(0.1초마다) 기준. 화면 체감 오탐은 sim/check.py 의 사건 단위 지표를 볼 것
    sublabel_recall: Dict[str, float]
    top_features: List[Tuple[str, float]]
    labels: List[str]
    confusion: List[List[int]]

    def to_dict(self) -> dict:
        return {
            "n_train": self.n_train, "n_test": self.n_test,
            "rf_accuracy": self.rf_accuracy, "lda_accuracy": self.lda_accuracy,
            "wrench_precision": self.wrench_precision, "wrench_recall": self.wrench_recall,
            "wrench_f1": self.wrench_f1, "false_alarms_per_min": self.false_alarms_per_min,
            "sublabel_recall": self.sublabel_recall, "top_features": self.top_features,
            "labels": self.labels, "confusion": self.confusion,
        }

    def format_summary(self) -> str:
        lines = [
            "=" * 74,
            f"  [검증] 학습 {self.n_train}개 / 검증 {self.n_test}개 (녹화 블록 단위로 나눔)",
            f"  Random Forest 정확도      : {self.rf_accuracy * 100:5.1f}%",
            f"  비교: LDA(직선 경계) 정확도: {self.lda_accuracy * 100:5.1f}%",
            f"  렌치 정밀도 / 재현율 / F1 : P={self.wrench_precision:.3f}  R={self.wrench_recall:.3f}  F1={self.wrench_f1:.3f}",
            f"  렌치 아닌데 렌치라 한 프레임: {self.false_alarms_per_min:.2f} 회/분 (안정화 전, 프레임 기준)",
        ]
        if self.sublabel_recall:
            lines.append("  [렌치 종류별 재현율]")
            for sub, rec in sorted(self.sublabel_recall.items()):
                lines.append(f"    - {sub:22s}: {rec * 100:5.1f}%")
        lines.append("  [특징 중요도 Top 8]")
        for name, score in self.top_features[:8]:
            lines.append(f"    {name:14s} {score * 100:5.1f}%  {'█' * int(score * 45)}")
        lines.append("=" * 74)
        return "\n".join(lines)


def guard_mask(labels: Sequence[str], blocks: Sequence[int], head_frames: int, tail_frames: int) -> np.ndarray:
    """라벨 블록의 앞 head_frames, 뒤 tail_frames 프레임을 학습에서 빼는 마스크 (True = 쓴다).

    앞: 키를 누른 직후에는 1.5초 창에 이전 동작이 남아 있고, 동작을 막 시작하는 중이다.
    뒤: 동작을 끝내고 키를 늦게 떼면 쉬는 모습에 동작 라벨이 붙는다.
    """
    n = len(labels)
    keep = np.ones(n, dtype=bool)
    if n == 0 or (head_frames <= 0 and tail_frames <= 0):
        return keep
    start = 0
    for i in range(1, n + 1):
        if i == n or labels[i] != labels[start] or blocks[i] != blocks[start]:
            keep[start:min(i, start + head_frames)] = False
            if tail_frames > 0:
                keep[max(start, i - tail_frames):i] = False
            start = i
    return keep


def block_temporal_split(
    y: Sequence[str],
    blocks: Sequence[int],
    test_ratio: float = 0.30,
    guard_frames: int = 15,
    groups: Optional[Sequence[str]] = None,
) -> Tuple[np.ndarray, np.ndarray]:
    """(클래스, 세부 라벨)마다 마지막 블록(들)을 검증용으로 뗀다. 블록이 하나뿐이면 시간순으로 자르고 1.5초 틈을 둔다.

    세부 라벨(groups)로 나누는 이유: 렌치 종류를 차례로 녹화하면(라쳇 → 스패너 → 육각렌치) 클래스 단위로
    '마지막 30% 블록'을 떼는 순간 육각렌치가 통째로 검증에만 들어가, 배운 적 없는 동작을 채점하게 된다.
    """
    train_idx: List[int] = []
    test_idx: List[int] = []
    by_label: Dict[Tuple[str, str], List[int]] = defaultdict(list)
    for idx, lbl in enumerate(y):
        by_label[(str(lbl), str(groups[idx]) if groups is not None else "")].append(idx)

    for _, indices in by_label.items():
        unique_blocks = sorted({int(blocks[i]) for i in indices})
        if len(unique_blocks) >= 2:
            n_test = max(1, int(round(len(unique_blocks) * test_ratio)))
            n_test = min(n_test, len(unique_blocks) - 1)
            test_blocks = set(unique_blocks[-n_test:])
            for i in indices:
                (test_idx if int(blocks[i]) in test_blocks else train_idx).append(i)
        else:
            n = len(indices)
            cut = int(n * (1.0 - test_ratio))
            train_end = max(1, cut - guard_frames)
            test_start = min(n - 1, cut)
            train_idx.extend(indices[:train_end])
            test_idx.extend(indices[test_start:])
    return np.asarray(train_idx, dtype=np.int64), np.asarray(test_idx, dtype=np.int64)


class WrenchClassifier:
    """100그루 Random Forest. 어떤 특징을 어떤 순서로 쓰는지(feature_names)를 같이 들고 다닌다."""

    def __init__(self, cfg: ModelConfig | None = None, feature_names: Sequence[str] = FEATURE_NAMES,
                 preset: str = "") -> None:
        self.cfg = cfg or ModelConfig()
        self.feature_names: Tuple[str, ...] = tuple(feature_names)
        self.preset = preset
        self.model: Optional[RandomForestClassifier] = None
        self.classes: List[str] = []
        self.wrench_idx: int = -1
        self.report: Optional[EvaluationReport] = None
        self.meta: Dict = {}

    def _build_rf(self) -> RandomForestClassifier:
        return RandomForestClassifier(
            n_estimators=self.cfg.n_estimators,
            max_depth=self.cfg.max_depth,
            min_samples_leaf=self.cfg.min_samples_leaf,
            class_weight="balanced",
            random_state=self.cfg.random_state,
            n_jobs=1,                      # 한 프레임씩 판단할 때는 1개가 가장 빠르다 (< 2 ms)
        )

    def fit_and_evaluate(
        self,
        X: np.ndarray,
        y: Sequence[str],
        blocks: Sequence[int],
        sublabels: Optional[Sequence[str]] = None,
        infer_hz: float = 10.0,
        refit_full: bool = True,
        quick: bool = False,
    ) -> Optional[EvaluationReport]:
        """블록 단위 검증 후 전체 데이터로 다시 학습. quick=True 면 검증 없이 바로 전체 학습."""
        X_arr = np.asarray(X, dtype=np.float32)
        y_arr = np.asarray(y)
        blocks_arr = np.asarray(blocks, dtype=np.int64)
        if X_arr.ndim != 2 or X_arr.shape[1] != len(self.feature_names):
            raise ValueError(f"특징 {len(self.feature_names)}개가 필요한데 {X_arr.shape[-1]}개가 들어왔습니다.")
        unique_y = set(y_arr)
        is_binary_wrench = "WRENCH" in unique_y
        if len(unique_y) < 2:
            raise ValueError(f"최소 2가지 이상의 동작이 필요합니다 (현재: {sorted(unique_y)}).")

        if quick:
            self.model = self._build_rf().fit(X_arr, y_arr)
            self._set_classes()
            self.report = None
            return None

        tr, te = block_temporal_split(y_arr, blocks_arr, self.cfg.test_ratio, self.cfg.guard_frames, groups=sublabels)
        rf_eval = self._build_rf().fit(X_arr[tr], y_arr[tr])
        rf_pred = rf_eval.predict(X_arr[te])
        rf_acc = float(np.mean(rf_pred == y_arr[te]))
        try:
            from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
            lda_acc = float(np.mean(LinearDiscriminantAnalysis().fit(X_arr[tr], y_arr[tr]).predict(X_arr[te]) == y_arr[te]))
        except Exception:
            lda_acc = float("nan")

        labels = sorted(unique_y)
        sublabel_recall: Dict[str, float] = {}
        if is_binary_wrench:
            y_true_bin = (y_arr[te] == "WRENCH").astype(np.int32)
            y_pred_bin = (rf_pred == "WRENCH").astype(np.int32)
            prec, rec, f1, _ = precision_recall_fscore_support(y_true_bin, y_pred_bin, average="binary", zero_division=0)
            non_wrench = y_true_bin == 0
            fpr_per_min = int(np.sum((y_pred_bin == 1) & non_wrench)) / max(float(np.sum(non_wrench)) / (infer_hz * 60.0), 1e-6)
            if sublabels is not None:
                sub_arr = np.asarray(sublabels)[te]
                for sub in sorted(set(sub_arr[y_true_bin == 1])):
                    mask = (sub_arr == sub) & (y_true_bin == 1)
                    if np.any(mask):
                        sublabel_recall[str(sub)] = float(np.mean(y_pred_bin[mask] == 1))
        else:
            # 다중 클래스(demo7 등): 전체 Macro 정밀도/재현율/F1 + 클래스별 재현율 전부 계산!
            prec, rec, f1, _ = precision_recall_fscore_support(y_arr[te], rf_pred, average="macro", zero_division=0)
            idle_mask = y_arr[te] == "IDLE"
            if np.any(idle_mask):
                fpr_per_min = int(np.sum((rf_pred != "IDLE") & idle_mask)) / max(float(np.sum(idle_mask)) / (infer_hz * 60.0), 1e-6)
            else:
                fpr_per_min = 0.0
            for cls in labels:
                m = y_arr[te] == cls
                if np.any(m):
                    sublabel_recall[str(cls)] = float(np.mean(rf_pred[m] == cls))

        self.report = EvaluationReport(
            n_train=int(len(tr)), n_test=int(len(te)),
            rf_accuracy=rf_acc, lda_accuracy=lda_acc,
            wrench_precision=float(prec), wrench_recall=float(rec), wrench_f1=float(f1),
            false_alarms_per_min=float(fpr_per_min),
            sublabel_recall=sublabel_recall,
            top_features=sorted(zip(self.feature_names, [float(v) for v in rf_eval.feature_importances_]),
                                key=lambda kv: kv[1], reverse=True),
            labels=labels,
            confusion=confusion_matrix(y_arr[te], rf_pred, labels=labels).tolist(),
        )
        self.model = self._build_rf().fit(X_arr, y_arr) if refit_full else rf_eval
        self._set_classes()
        return self.report

    def _set_classes(self) -> None:
        self.classes = [str(c) for c in self.model.classes_]
        self.wrench_idx = self.classes.index("WRENCH") if "WRENCH" in self.classes else -1

    # ── 판단 ──

    def predict_proba_dict(self, feats: Mapping[str, float]) -> Dict[str, float]:
        if self.model is None:
            raise RuntimeError("모델이 학습/로드되지 않았습니다.")
        vec = np.asarray([[feats[k] for k in self.feature_names]], dtype=np.float32)
        return {c: float(p) for c, p in zip(self.classes, self.model.predict_proba(vec)[0])}

    def predict_wrench_proba(self, feature_vector: Sequence[float]) -> Tuple[float, str]:
        if self.model is None:
            raise RuntimeError("모델이 학습/로드되지 않았습니다.")
        probs = self.model.predict_proba(np.asarray([feature_vector], dtype=np.float32))[0]
        return float(probs[self.wrench_idx]), self.classes[int(np.argmax(probs))]

    @property
    def importances(self) -> List[Tuple[str, float]]:
        if self.model is None:
            return []
        return sorted(zip(self.feature_names, [float(v) for v in self.model.feature_importances_]),
                      key=lambda kv: kv[1], reverse=True)

    # ── 저장 ──

    def save(self, path: Path) -> None:
        if self.model is None:
            raise RuntimeError("학습 안 된 모델은 저장할 수 없습니다.")
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "schema_version": 3,
            "preset": self.preset,
            "feature_names": list(self.feature_names),
            "classes": list(self.classes),
            "model": self.model,
            "report": self.report,
            "meta": self.meta,
        }
        with path.open("wb") as fp:
            pickle.dump(payload, fp)

    @classmethod
    def load(cls, path: Path, cfg: ModelConfig | None = None,
             expected_features: Optional[Sequence[str]] = None) -> "WrenchClassifier":
        with path.open("rb") as fp:
            payload = _OldNameUnpickler(fp).load()
        names = tuple(payload.get("feature_names", ()))
        if expected_features is not None and names != tuple(expected_features):
            raise ValueError(f"{path.name}: 특징 목록이 다릅니다 (파일 {len(names)}개, 기대 {len(expected_features)}개).")
        inst = cls(cfg=cfg, feature_names=names or FEATURE_NAMES, preset=payload.get("preset", "v2"))
        inst.model = payload["model"]
        inst.classes = [str(c) for c in payload["classes"]]
        inst.wrench_idx = inst.classes.index("WRENCH")
        inst.report = payload.get("report")
        inst.meta = payload.get("meta", {})
        return inst
