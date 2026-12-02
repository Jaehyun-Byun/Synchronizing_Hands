# Synchronizing Hands

손동작을 인식해 상대 손목 화면에 아이콘으로 보여 주는 웨어러블. 지금은 기능 1(손동작 인식)만 만든다.

## 폴더

| 폴더 | 어디서 도나 |
|---|---|
| `pico/` | Pico W (MicroPython) |
| `pc/` | 노트북 (Python) |
| `_archive/` | 예전 코드. 참고용, Git에 안 올림 |

## 세팅 기록

### 1단계: 노트북 Python 환경
```powershell
uv sync
```
```powershell
uv run mpremote --version
```
`uv sync`는 `pyproject.toml`을 읽어 `.venv/`를 만들고 `mpremote`를 설치한다.
