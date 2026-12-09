"""시뮬레이터.

  world.py / actions.py / scenarios.py  현실 시뮬레이터: 사람·센서·Wi-Fi 를 흉내 내 W1 패킷을 만든다
  scoring.py / check.py / tune.py       판단 시스템 채점·비교(sim/check.py)·문턱 찾기
  figma_v1_features.py                  비교 기준: 예전 Feature_1/Wrench 특징 코드 사본 (고치지 말 것)
  synthetic_bench.py                    단위 테스트용 간단한 신호 발생기 (tests/ 가 쓴다)
"""

from .synthetic_bench import ScenarioSpec, SyntheticBench

__all__ = ["ScenarioSpec", "SyntheticBench"]
