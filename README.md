CC# Synchronizing Hands

손동작을 인식해 상대 손목 화면에 아이콘으로 보여 주는 웨어러블. 지금은 기능 1(손동작 인식)만 만든다.

## 폴더

| 폴더 | 어디서 도나 |
|---|---|
| `pico/lib/` | Pico 안에 넣어 두는 부품 (설정, Wi-Fi 연결) |
| `pico/tests/` | Pico에서 단계별로 실행해 보는 코드 |
| `pc/tests/` | 노트북에서 단계별로 실행해 보는 코드 (`pico/tests`와 번호가 같으면 짝) |
| `_archive/` | 예전 코드. 참고용, Git에 안 올림 |

Pico에 코드를 넣고 실행하는 방법: [pico/README.md](pico/README.md)

## 세팅 기록

### 1단계: 노트북 Python 환경
```powershell
uv sync
```
```powershell
uv run mpremote --version
```
`uv sync`는 `pyproject.toml`을 읽어 `.venv/`를 만들고 `mpremote`를 설치한다.
