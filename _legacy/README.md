# _legacy/ — 안 쓰거나 예전 구현 버전 보관함

현재 ESP32 암밴드 메인 파이프라인에서는 직접 개발·사용하지 않는 구버전 파일들을 구분해 보관하는 폴더입니다.
나중에 히스토리를 참고하거나 필요할 때 꺼내 쓸 수 있도록 삭제하지 않고 남겨 두었습니다.

| 파일 | 원래 위치 | 무엇이었고 왜 레거시인가? |
| :--- | :--- | :--- |
| `pico_make_icons.py` | `tools/make_icons.py` | 예전 **Raspberry Pi Pico** 시절 보조자 원형 화면(`pico/lib/icons.py`)용 픽셀 아이콘 생성 스크립트. 현재 ESP32로 전환되어 `pico/` 폴더가 존재하지 않음 |
| `figma_v1_features.py` | `main/sim/figma_v1_features.py` | 프로젝트 최초 설계(v1, Figma 수식 기반 21특징) 사본. 현재 메인 엔진은 `app/engine/`(v3 · `demo7`)을 사용하며, `app/sim/check.py`에서 구버전 대비 성능 비교 시에만 참고 로드됨 |
| `slicer_result.json` | `result.json` (루트) | 3D 프린터 슬라이서 내보내기 시 프로젝트 루트에 생성되었던 임시 메타데이터 파일 |
