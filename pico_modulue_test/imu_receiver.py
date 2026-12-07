# IMU 전용 수신 테스트 (보조자 Pico WH: E6635C08CB332D2E)
# 노트북(imu_relay.py)에서 'UP' 또는 'DOWN'을 받아 원형 화면 GC9A01에 화살표를 표시한다.
# Pico 안에 이미 있는 config.py, wifi.py만 사용하며 GC9A01 드라이버가 내장되어 있다.
#
# 배선 (도면 기준):
#   VCC -> 3V3  (36번 핀, 5행 j)
#   GND -> GND  (38번 핀, 3행 j)
#   SCL -> GP10 (14번 핀, 14행 a)
#   SDA -> GP11 (15번 핀, 15행 a)
#   DC  -> GP8  (11번 핀, 11행 a)
#   CS  -> GP9  (12번 핀, 12행 a)
#   RST -> GP12 (16번 핀, 16행 a)
#   BL  -> GP13 (17번 핀, 17행 a)
#
# 실행 (프로젝트 폴더에서):
#   uv run mpremote connect id:E6635C08CB332D2E run pico_modulue_test/imu_receiver.py

import socket
import time
from machine import SPI, Pin

import wifi

PORT = 6001

# ---------- GC9A01 핀 설정 (도면 기준) ----------
LCD_SPI_ID = 1
LCD_SCK = 10
LCD_MOSI = 11
LCD_DC = 8
LCD_CS = 9
LCD_RST = 12
LCD_BL = 13

W = H = 240


def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


BLACK = 0x0000
GREEN = rgb(0, 220, 90)
ORANGE = rgb(255, 140, 0)

_INIT = (
    (0xEF, b""), (0xEB, b"\x14"), (0xFE, b""), (0xEF, b""), (0xEB, b"\x14"),
    (0x84, b"\x40"), (0x85, b"\xFF"), (0x86, b"\xFF"), (0x87, b"\xFF"), (0x88, b"\x0A"),
    (0x89, b"\x21"), (0x8A, b"\x00"), (0x8B, b"\x80"), (0x8C, b"\x01"), (0x8D, b"\x01"),
    (0x8E, b"\xFF"), (0x8F, b"\xFF"), (0xB6, b"\x00\x20"),
    (0x36, b"\x08"), (0x3A, b"\x05"),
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
    (0x35, b""), (0x21, b""),
)


class GC9A01:
    def __init__(self, baud=20_000_000):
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

        self.rst(0)
        time.sleep_ms(50)
        self.rst(1)
        time.sleep_ms(120)
        for cmd, data in _INIT:
            self._cmd(cmd, data)
        self._cmd(0x11)
        time.sleep_ms(120)
        self._cmd(0x29)
        time.sleep_ms(20)
        self.bl(1)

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

    def triangle(self, cx, tip_y, base_y, half_w, color):
        n = abs(base_y - tip_y)
        step = 1 if base_y > tip_y else -1
        for i in range(n):
            hw = half_w * i // n
            self.rect(cx - hw, tip_y + i * step, 2 * hw + 1, 1, color)


def draw_arrow(lcd, up):
    lcd.rect(35, 30, 170, 180, BLACK)
    if up:
        lcd.triangle(120, 40, 125, 75, GREEN)
        lcd.rect(95, 125, 50, 75, GREEN)
    else:
        lcd.triangle(120, 200, 115, 75, ORANGE)
        lcd.rect(95, 40, 50, 75, ORANGE)


def main():
    time.sleep_ms(200)  # 전원 인가 직후 안정화 대기
    led = Pin("LED", Pin.OUT)
    lcd = GC9A01()
    lcd.fill(BLACK)

    while True:
        try:
            wlan = wifi.connect(15)
            break
        except Exception as e:
            print("Wi-Fi 재시도:", e)
            led.toggle()
            time.sleep(2)
    pc = (wifi.find_pc(wlan), PORT)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", PORT))
    sock.settimeout(1.0)
    sock.sendto(b"HELLO", pc)
    print("IMU 방향 신호 기다리는 중... (Ctrl+C로 멈춤)")

    current = None
    try:
        while True:
            try:
                data, _ = sock.recvfrom(32)
            except OSError:
                sock.sendto(b"HELLO", pc)
                continue

            if data not in (b"UP", b"DOWN"):
                continue

            if data != current:
                current = data
                if current == b"UP":
                    draw_arrow(lcd, True)
                    print("표시: 위 화살표 (정방향)")
                else:
                    draw_arrow(lcd, False)
                    print("표시: 아래 화살표 (뒤집힘)")
                led.toggle()
    except KeyboardInterrupt:
        pass
    finally:
        led.off()
        lcd.fill(BLACK)
        lcd.bl(0)
        sock.close()
        print("끝")


if __name__ == "__main__":
    main()
