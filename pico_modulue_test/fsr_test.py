# FSR 2개(엄지 + 검지) 테스트 코드 (숙련자 Pico 2 W: 32B869F718D97AF9)
# 엄지와 검지에 FSR을 각각 붙여, 한쪽만 어딘가에 닿은 경우는 무시하고
# "엄지 + 검지가 동시에 눌렸을 때만" OK 사인으로 판정한다.
#
# 배선 (400홀 30행 브레드보드 기준, 위쪽 + / - 전원 레일 사용):
#   [전원 레일]  5행 j (3V3 · 36번) -> (+) 레일 / 3행 j (GND · 38번) -> (-) 레일
#   [엄지 FSR 1] (+) 레일 ── FSR1 ── 23행 (23행 i -> 7행 i GP28 / 23행 j -- 10kΩ -- (-) 레일)
#   [검지 FSR 2] (+) 레일 ── FSR2 ── 27행 (27행 i -> 9행 j GP27 / 27행 j -- 10kΩ -- (-) 레일)
#   * FSR과 10kΩ 저항 모두 극성(방향)이 없습니다.
#   * 안 누름: 0~20 / 살짝 닿음: 40~250 / 꾹 맞닿음: 300~950 (0~1023 기준)
#
# 실행 방법 (프로젝트 폴더에서):
#   uv run mpremote connect id:32B869F718D97AF9 run pico_modulue_test/fsr_test.py

import time
from machine import ADC, Pin

THUMB_PIN = 28     # 엄지: GP28 = ADC2 (34번 핀)
INDEX_PIN = 27     # 검지: GP27 = ADC1 (32번 핀)

PRESS_ON = 300     # 이 값(0~1023)보다 크면 "눌림"
PRESS_OFF = 150    # 눌린 뒤엔 이 값보다 내려가야 "뗌" (경계 깜빡임 방지)


def read_val(adc, samples=8):
    total = 0
    for _ in range(samples):
        total += adc.read_u16()
    return (total // samples) >> 6  # 0 ~ 1023 (프로젝트 공통 기준)


def bar(val, width=14):
    filled = min(width, max(0, val * width // 1023))
    return "#" * filled + "." * (width - filled)


def check_startup(name, val, pin_desc):
    if val > 800:
        print("[주의]", name, "시작 값이 매우 높음(", val, ") ->", pin_desc, "쪽 10kΩ 저항의 GND(33번) 연결 확인")
    elif val > 120:
        print("[주의]", name, "시작 값이 다소 높음(", val, ") ->", pin_desc, "및 10kΩ 저항 접촉 확인")


def main():
    adc_thumb = ADC(Pin(THUMB_PIN))
    adc_index = ADC(Pin(INDEX_PIN))
    led = Pin("LED", Pin.OUT)
    led.off()

    print("=== FSR 2개 (엄지 + 검지) OK 사인 테스트 ===")
    print("엄지: GP28(34번) | 검지: GP27(32번) | 기준: 누름 >", PRESS_ON, "/ 뗌 <", PRESS_OFF)
    print("각 손가락만 따로 눌러 보고, 두 손가락을 맞대어 OK 사인도 해보세요. (Ctrl+C 종료)\n")

    check_startup("엄지", read_val(adc_thumb, 16), "GP28(34번)")
    check_startup("검지", read_val(adc_index, 16), "GP27(32번)")

    thumb_on = False
    index_on = False
    t_min, t_max = 1023, 0
    i_min, i_max = 1023, 0

    try:
        while True:
            tv = read_val(adc_thumb)
            iv = read_val(adc_index)

            if tv < t_min: t_min = tv
            if tv > t_max: t_max = tv
            if iv < i_min: i_min = iv
            if iv > i_max: i_max = iv

            thumb_on = tv > (PRESS_OFF if thumb_on else PRESS_ON)
            index_on = iv > (PRESS_OFF if index_on else PRESS_ON)
            ok = thumb_on and index_on

            led.value(1 if ok else 0)

            if ok:
                status = ">>> OK 사인! (엄지+검지) <<<"
            elif thumb_on:
                status = "엄지만 눌림 (OK 아님)"
            elif index_on:
                status = "검지만 눌림 (OK 아님)"
            else:
                status = "안 누름"

            print(
                "엄지:{:4d} [{}] | 검지:{:4d} [{}] | {}".format(
                    tv, bar(tv), iv, bar(iv), status
                )
            )
            time.sleep_ms(120)
    except KeyboardInterrupt:
        pass
    finally:
        led.off()
        print("\n=== 테스트 종료 ===")
        print("엄지 범위:", t_min, "~", t_max, "| 검지 범위:", i_min, "~", i_max)
        rec = min(
            (t_min + t_max) // 2 if t_max > t_min + 60 else PRESS_ON,
            (i_min + i_max) // 2 if i_max > i_min + 60 else PRESS_ON,
        )
        print("추천 OK 기준값(PRESS_ON): 약", rec)


if __name__ == "__main__":
    main()
