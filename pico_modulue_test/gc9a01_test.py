# 원형 화면 GC9A01 (1.28인치, 240x240) 단독 테스트 코드
# 외부 파일(pins.py, gc9a01.py) 없이 이 파일 하나만 바로 실행해서 화면이 켜지는지 확인한다.
#
# 배선 (보조자 Pico WH 기준, 도면과 동일)
#   VCC -> 3V3  (36번 핀, 5행 j)
#   GND -> GND  (38번 핀, 3행 j)
#   SCL -> GP10 (14번 핀, 14행 a)
#   SDA -> GP11 (15번 핀, 15행 a)
#   DC  -> GP8  (11번 핀, 11행 a)
#   CS  -> GP9  (12번 핀, 12행 a)
#   RST -> GP12 (16번 핀, 16행 a)
#   BL  -> GP13 (17번 핀, 17행 a, 화면에 BL 핀이 있으면 연결)
#
# 실행 방법 (프로젝트 폴더에서):
#   uv run mpremote run pico_modulue_test/gc9a01_test.py
#   (Pico가 2대 꽂혀 있으면: uv run mpremote connect id:E6635C08CB332D2E run pico_modulue_test/gc9a01_test.py)

import time
from machine import SPI, Pin

# ---------- 핀 설정 (도면 기준) ----------
LCD_SPI_ID = 1
LCD_SCK = 10   # SCL (14번 핀)
LCD_MOSI = 11  # SDA (15번 핀)
LCD_DC = 8     # DC  (11번 핀)
LCD_CS = 9     # CS  (12번 핀)
LCD_RST = 12   # RST (16번 핀)
LCD_BL = 13    # BL  (17번 핀)

W = H = 240


def rgb(r, g, b):
    """0~255 RGB 색을 16비트(RGB565) 화면 색으로 변환"""
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


BLACK = 0x0000
WHITE = 0xFFFF
RED = rgb(255, 0, 0)
GREEN = rgb(0, 220, 90)
BLUE = rgb(0, 120, 255)
YELLOW = rgb(255, 210, 0)

# GC9A01 초기화 시퀀스 (제조사 권장 순서)
_INIT = (
    (0xEF, b""), (0xEB, b"\x14"), (0xFE, b""), (0xEF, b""), (0xEB, b"\x14"),
    (0x84, b"\x40"), (0x85, b"\xFF"), (0x86, b"\xFF"), (0x87, b"\xFF"), (0x88, b"\x0A"),
    (0x89, b"\x21"), (0x8A, b"\x00"), (0x8B, b"\x80"), (0x8C, b"\x01"), (0x8D, b"\x01"),
    (0x8E, b"\xFF"), (0x8F, b"\xFF"), (0xB6, b"\x00\x20"),
    (0x36, b"\x08"),                    # 화면 방향, BGR 순서
    (0x3A, b"\x05"),                    # 16비트 색 (RGB565)
    (0x90, b"\x08\x08\x08\x08"), (0xBD, b"\x06"), (0xBC, b"\x00"), (0xFF, b"\x60\x01\x04"),
    (0xC3, b"\x13"), (0xC4, b"\x13"), (0xC9, b"\x22"), (0xBE, b"\x11"), (0xE1, b"\x10\x0E"),
    (0xDF, b"\x21\x0C\x02"),
    (0xF0, b"\x45\x09\x08\x08\x26\x2A"), (0xF1, b"\x43\x70\x72\x36\x37\x6F"),
    (0xF2, b"\x45\x09\x08\x08\x26\x2A"), (0xF3, b"\x43\x70\x72\x36\x37\x6F"),
    (0xED, b"\x1B\x0B"), (0xAE, b"\x77"), (0xCD, b"\x63"),
    (0x70, b"\x07\x07\x04\x0E\x0F\x09\x07\x08\x03"), (0xE8, b"\x34"),
    (0x62, b"\x18\x0D\x71\xED\x70\x70\x18\x0F\x71\xEF\x70\x70"),
    (0x63, b"\x18\x11\x71\xF1\x70\x70\x18\x13\x71\xF3\x70\x70"),
    (0x64, b"\x28\x29\xF1\x01\xF1\x00\x07"),
    (0x66, b"\x3C\x00\xCD\x67\x45\x45\x10\x00\x00\x00"),
    (0x67, b"\x00\x3C\x00\x00\x00\x01\x54\x10\x32\x98"),
    (0x74, b"\x10\x85\x80\x00\x00\x4E\x00"), (0x98, b"\x3E\x07"),
    (0x35, b""), (0x21, b""),           # 색 반전 켬 (GC9A01 정상 색 출력용)
)


class GC9A01:
    def __init__(self, baud=20_000_000):
        # 브레드보드 점퍼선 안정성을 위해 20MHz 사용 (40_000_000도 가능)
        self.spi = SPI(
            LCD_SPI_ID,
            baudrate=baud,
            polarity=0,
            phase=0,
            sck=Pin(LCD_SCK),
            mosi=Pin(LCD_MOSI),
        )
        self.dc = Pin(LCD_DC, Pin.OUT, value=0)
        self.cs = Pin(LCD_CS, Pin.OUT, value=1)
        self.rst = Pin(LCD_RST, Pin.OUT, value=1)
        self.bl = Pin(LCD_BL, Pin.OUT, value=0)

        self._row = bytearray(W * 2)
        self._color = -1
        self._win = bytearray(4)

        # 하드웨어 리셋
        self.rst(0)
        time.sleep_ms(50)
        self.rst(1)
        time.sleep_ms(120)

        for cmd, data in _INIT:
            self._cmd(cmd, data)
        self._cmd(0x11)  # Sleep Out
        time.sleep_ms(120)
        self._cmd(0x29)  # Display On
        time.sleep_ms(20)
        self.bl(1)       # 백라이트 켜기

    def _cmd(self, cmd, data=b""):
        self.cs(0)
        self.dc(0)
        self.spi.write(bytes((cmd,)))
        if data:
            self.dc(1)
            self.spi.write(data)
        self.cs(1)

    def _window(self, x, y, w, h):
        b = self._win
        b[0], b[1], b[2], b[3] = x >> 8, x & 0xFF, (x + w - 1) >> 8, (x + w - 1) & 0xFF
        self._cmd(0x2A, b)
        b[0], b[1], b[2], b[3] = y >> 8, y & 0xFF, (y + h - 1) >> 8, (y + h - 1) & 0xFF
        self._cmd(0x2B, b)

    def rect(self, x, y, w, h, color):
        if w <= 0 or h <= 0:
            return
        row = self._row
        if color != self._color:
            hi, lo = color >> 8, color & 0xFF
            for i in range(0, W * 2, 2):
                row[i] = hi
                row[i + 1] = lo
            self._color = color
        line = memoryview(row)[:w * 2]
        self._window(x, y, w, h)
        self.cs(0)
        self.dc(0)
        self.spi.write(b"\x2C")
        self.dc(1)
        for _ in range(h):
            self.spi.write(line)
        self.cs(1)

    def fill(self, color):
        self.rect(0, 0, W, H, color)

    def circle(self, cx, cy, r, color):
        for dy in range(-r, r + 1):
            hw = int((r * r - dy * dy) ** 0.5)
            self.rect(cx - hw, cy + dy, 2 * hw + 1, 1, color)


def main():
    led = Pin("LED", Pin.OUT)
    led.on()

    print("GC9A01 초기화 중...")
    lcd = GC9A01()
    print("초기화 완료! 색상 테스트를 시작합니다. (Ctrl+C로 종료)")

    colors = (
        ("빨강 (RED)", RED),
        ("초록 (GREEN)", GREEN),
        ("파랑 (BLUE)", BLUE),
        ("흰색 (WHITE)", WHITE),
    )

    try:
        while True:
            for name, color in colors:
                led.toggle()
                print("화면 채우기:", name)
                lcd.fill(color)
                time.sleep(1.0)

            led.toggle()
            print("원형 패턴 표시")
            lcd.fill(BLACK)
            lcd.circle(120, 120, 95, GREEN)
            lcd.circle(120, 120, 55, YELLOW)
            lcd.circle(120, 120, 20, BLACK)
            time.sleep(2.0)
    except KeyboardInterrupt:
        pass
    finally:
        lcd.fill(BLACK)
        lcd.bl(0)
        led.off()
        print("테스트 종료")


if __name__ == "__main__":
    main()
