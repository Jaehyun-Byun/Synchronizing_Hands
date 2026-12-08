"""대시보드 연결부(hub/dashboard_view.py)가 dashboard/hub.py 와 같은 모양의 상태를 내는지 확인한다.

대시보드 화면(dashboard/web)은 dashboard/hub.py 의 full_state() 모양을 읽는다.
다른 사람이 dashboard/hub.py 의 상태 키를 바꾸면 이 테스트가 실패한다 → hub/dashboard_view.py 를 맞춘다.
"""

from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from Hands_WRENCH.hub.core import Hub
from Hands_WRENCH.hub.dashboard_view import DashboardView, dumps
from Hands_WRENCH.sim.synthetic_bench import SyntheticBench

DASH = Path(__file__).resolve().parents[2] / "dashboard" / "hub.py"
NESTED = ("net", "recording", "train", "dataset", "strips", "raw", "norm", "orient", "opts", "conn", "infer")


@unittest.skipUnless(DASH.exists(), "dashboard/hub.py 가 없음")
class DashboardContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.packets = SyntheticBench(seed=5).generate_scenario("WRENCH_RATCHET", 3.0)
        spec = importlib.util.spec_from_file_location("dashboard_hub_contract", DASH)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        ref = mod.DashboardHub(udp_enabled=False)      # UDP 를 열지 않는다 (data/ 는 읽기만)
        try:
            with ref.lock:
                for p in cls.packets:
                    ref._process_packet(p, False)
            cls.want = ref.full_state()
        finally:
            ref.close()
        cls.tmp = tempfile.TemporaryDirectory()
        hub = Hub(Path(cls.tmp.name), udp=False)
        view = DashboardView(hub)
        for p in cls.packets:
            hub.on_packet(p)
        cls.got = view.full_state()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_top_level_keys(self) -> None:
        missing = set(self.want) - set(self.got)
        self.assertFalse(missing, f"대시보드가 읽는 키가 연결부에 없음: {sorted(missing)}")

    def test_nested_keys(self) -> None:
        for k in NESTED:
            if isinstance(self.want.get(k), dict):
                self.assertIsInstance(self.got.get(k), dict, k)
                missing = set(self.want[k]) - set(self.got[k])
                self.assertFalse(missing, f"{k} 안의 키가 없음: {sorted(missing)}")

    def test_value_kinds(self) -> None:
        for k, v in self.want.items():
            g = self.got.get(k)
            if v is None or g is None:
                continue
            for kind in (dict, list, bool, str):
                self.assertEqual(isinstance(v, kind), isinstance(g, kind), f"{k}: {type(v).__name__} ↔ {type(g).__name__}")

    def test_strips_lengths(self) -> None:
        for k in ("emg1", "emg2", "omega"):
            self.assertEqual(len(self.want["strips"][k]), len(self.got["strips"][k]), k)
        self.assertEqual(len(self.got["strips"]["fmg"]), 4)
        self.assertEqual(len(self.got["strips"]["tip"]), 4)

    def test_valid_json(self) -> None:
        json.loads(dumps(self.got))       # NaN 이 섞이면 브라우저가 못 읽는다


if __name__ == "__main__":
    unittest.main()
