"""대시보드 연결부(hub/dashboard_view.py)가 대시보드 화면이 읽는 모양의 상태를 내는지 확인한다.

기준은 tests/fixtures/dashboard_contract.json (대시보드가 읽는 키와 값 종류).
대시보드 화면(hands/web/dashboard)이 새 키를 읽게 바꾸면 dashboard_view.py 와 이 fixture 를 같이 고친다.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from hands.hub.core import Hub
from hands.hub.dashboard_view import DashboardView, dumps
from hands.sim.synthetic_bench import SyntheticBench

WANT = json.loads((Path(__file__).resolve().parent / "fixtures" / "dashboard_contract.json").read_text(encoding="utf-8"))
KINDS = {"dict": dict, "list": list, "bool": bool, "str": str}


class DashboardContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        packets = SyntheticBench(seed=5).generate_scenario("WRENCH_RATCHET", 3.0)
        cls.tmp = tempfile.TemporaryDirectory()
        hub = Hub(Path(cls.tmp.name), udp=False)
        view = DashboardView(hub)
        for p in packets:
            hub.on_packet(p)
        cls.got = view.full_state()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_top_level_keys(self) -> None:
        missing = set(WANT["top"]) - set(self.got)
        self.assertFalse(missing, f"대시보드가 읽는 키가 연결부에 없음: {sorted(missing)}")

    def test_nested_keys(self) -> None:
        for k, keys in WANT["nested"].items():
            self.assertIsInstance(self.got.get(k), dict, k)
            missing = set(keys) - set(self.got[k])
            self.assertFalse(missing, f"{k} 안의 키가 없음: {sorted(missing)}")

    def test_value_kinds(self) -> None:
        for k, kind in WANT["top"].items():
            g = self.got.get(k)
            if kind in ("none", "number") or g is None:
                continue
            self.assertIsInstance(g, KINDS[kind], f"{k}: {kind} 이어야 함, {type(g).__name__}")

    def test_strips_lengths(self) -> None:
        for k, n in WANT["strip_len"].items():
            self.assertEqual(n, len(self.got["strips"][k]), k)
        self.assertEqual(len(self.got["strips"]["fmg"]), 4)
        self.assertEqual(len(self.got["strips"]["tip"]), 4)

    def test_action_groups_loaded(self) -> None:
        from hands.hub.dashboard_view import load_action_groups
        self.assertGreater(len(load_action_groups()), 0, "hub/action_groups.json 을 못 읽음")

    def test_valid_json(self) -> None:
        json.loads(dumps(self.got))       # NaN 이 섞이면 브라우저가 못 읽는다


if __name__ == "__main__":
    unittest.main()
