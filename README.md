# Synchronizing Hands

두 사람이 함께 일하는 웨어러블. 숙련자가 장갑과 팔뚝 슬리브를 끼고 렌치를 돌리면, 노트북이 판단해 보조자 손목 원형 화면에 알린다.

```text
숙련자 Pico ──센서 W1 (1초 50번, UDP 6100)──▶ 노트북 허브 ──판단 WR (1초 10번, UDP 6101)──▶ 보조자 Pico
                                                  │
                                                  └─▶ 브라우저  작업대   http://127.0.0.1:8765
                                                               대시보드 http://127.0.0.1:8765/dashboard/
```

## 폴더

| 폴더 | 무엇 | 자세히 |
|---|---|---|
| `hands/` | **노트북 쪽 본체**: 판단 엔진, 허브, 웹 작업대와 대시보드, 시뮬레이터, 시험 | [hands/README.md](hands/README.md) |
| `pico/` | **Pico 쪽**: 펌웨어(`firmware/`), 부품(`lib/`), 부품 점검(`checks/`) | [pico/README.md](pico/README.md) |
| `tools/` | 개발 도구 (`make_icons.py`: 보조자 화면 그림 만들기) | |
| `_archive/` | 예전 코드. 참고용, Git에 안 올림 | |

## 처음 한 번

```powershell
uv sync
```
`pyproject.toml`을 읽어 `.venv/`를 만들고 `mpremote`, `numpy`, `scikit-learn`을 설치한다.
Pico 설정은 [pico/README.md](pico/README.md) "처음 한 번".

## 자주 쓰는 명령

| 하고 싶은 것 | 명령 |
|---|---|
| 허브 + 대시보드 (가상 데이터) | `uv run python -m hands.hub --open` |
| 허브 + 대시보드 (실제 Pico) | `uv run python -m hands.hub --source live --open` |
| 학습 전, 검지 압력으로 바로 켜기 | 위 명령 끝에 `--trigger index` |
| 판단 방식 시뮬 비교 | `uv run python -m hands.sim.check` |
| 코드 시험 | `uv run python -m unittest discover -s hands/tests -t .` |
| 보조자 화면 그림 다시 만들기 | `uv run python tools/make_icons.py` |

## 꼭 지킬 것

- `pico/lib/config.py`는 GitHub에 올리지 않는다 (Wi-Fi 비밀번호)
- 노트북 허브는 한 번에 하나만 켠다 (UDP 6002, 6100, 6101을 혼자 씀)
- Pico Wi-Fi는 2.4GHz만
