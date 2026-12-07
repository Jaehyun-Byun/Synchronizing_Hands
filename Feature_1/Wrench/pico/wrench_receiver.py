# [실습 5] 보조자 Pico WH — 원형 화면(GC9A01) 렌치돌리기 수신기 ('WR' 10바이트, UDP 6101)
#
# PC(step5_realtime_wrench.py)에서 판정 결과를 받아 GC9A01 원형 디스플레이에 표시한다.
#   - IDLE (state=0)   : 어두운 회색 외곽 링 + 중앙 대기 원
#   - WRENCH (state=1) : 밝은 초록 외곽 링 + 파란 회전 화살표 + 렌치/너트 그래픽
#   - GC9A01 드라이버가 내장되어 있어 Pico에 이미 있는 config.py, wifi.py만 필요하다.
#
# 실행 (프로젝트 루트에서):
#   uv run mpremote connect id:E6635C08CB332D2E run Feature_1/Wrench/pico/wrench_receiver.py

import math
import socket
import time
from machine import SPI, Pin

import wifi

PORT = 6101
STATE_IDLE = 0
STATE_WRENCH = 1

# GC9A01 핀 배치 (기존 도면과 동일)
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
WHITE = 0xFFFF
GRAY = rgb(95, 105, 120)
DARK_GRAY = rgb(45, 52, 64)
GREEN = rgb(34, 211, 102)
BLUE = rgb(56, 152, 255)
SILVER = rgb(215, 222, 232)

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
            LCD_SPI_ID, baudrate=baud, polarity=0, phase=0,
            sck=Pin(LCD_SCK), mosi=Pin(LCD_MOSI),
        )
        self.dc = Pin(LCD_DC, Pin.OUT, value=0)
        self.cs = Pin(LCD_CS, Pin.OUT, value=1)
        self.rst = Pin(LCD_RST, Pin.OUT, value=1)
        self.bl = Pin(LCD_BL, Pin.OUT, value=0)
        self._row = bytearray(W * 2)
        self._color = -1
        self._win = bytearray(4)

        self.rst(0); time.sleep_ms(40); self.rst(1); time.sleep_ms(120)
        for cmd, data in _INIT:
            self._cmd(cmd, data)
        self._cmd(0x11); time.sleep_ms(120)
        self._cmd(0x29); time.sleep_ms(20)
        self.bl(1)

    def _cmd(self, cmd, data=b""):
        self.cs(0); self.dc(0)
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
        if x < 0: w += x; x = 0
        if y < 0: h += y; y = 0
        if x + w > W: w = W - x
        if y + h > H: h = H - y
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
        self.cs(0); self.dc(0)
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

    def ring(self, cx, cy, r_out, r_in, color):
        ro2 = r_out * r_out
        ri2 = r_in * r_in
        for dy in range(-r_out, r_out + 1):
            dy2 = dy * dy
            hw_out = int((ro2 - dy2) ** 0.5)
            if dy2 >= ri2:
                self.rect(cx - hw_out, cy + dy, 2 * hw_out + 1, 1, color)
            else:
                hw_in = int((ri2 - dy2) ** 0.5)
                w = hw_out - hw_in
                if w > 0:
                    self.rect(cx - hw_out, cy + dy, w, 1, color)
                    self.rect(cx + hw_in + 1, cy + dy, w, 1, color)

    def thick_line(self, x0, y0, x1, y1, r, color):
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for i in range(0, steps + 1, 2):
            x = x0 + (x1 - x0) * i // steps
            y = y0 + (y1 - y0) * i // steps
            self.circle(x, y, r, color)


def draw_idle(lcd):
    lcd.ring(120, 120, 118, 106, GRAY)
    lcd.circle(120, 120, 96, BLACK)
    lcd.ring(120, 120, 34, 28, DARK_GRAY)
    lcd.circle(120, 120, 12, GRAY)


def draw_wrench(lcd):
    # 초록 활성 외곽 링
    lcd.ring(120, 120, 118, 106, GREEN)
    lcd.circle(120, 120, 96, BLACK)

    # 상단 파란색 회전 화살표 호 (약 -150° ~ -25°)
    cx, cy, rad = 112, 114, 58
    for deg in range(-150, -25, 5):
        a = math.radians(deg)
        px = cx + int(rad * math.cos(a))
        py = cy + int(rad * math.sin(a))
        lcd.circle(px, py, 5, BLUE)
    # 화살표 머리 (오른쪽 끝)
    lcd.circle(cx + int(rad * math.cos(math.radians(-25))),
               cy + int(rad * math.sin(math.radians(-25))), 8, BLUE)
    lcd.thick_line(156, 78, 168, 92, 4, BLUE)
    lcd.thick_line(174, 76, 168, 92, 4, BLUE)

    # 렌치 손잡이 (대각선 은백색)
    lcd.thick_line(106, 118, 162, 174, 11, SILVER)
    lcd.circle(162, 174, 13, WHITE)
    lcd.circle(162, 174, 5, BLACK)

    # 볼트 너트 머리 + 중앙 구멍
    lcd.circle(100, 112, 26, SILVER)
    lcd.circle(100, 112, 14, DARK_GRAY)
    lcd.circle(100, 112, 7, BLACK)


def main():
    time.sleep_ms(200)
    led = Pin("LED", Pin.OUT)
    lcd = GC9A01()
    lcd.fill(BLACK)
    draw_idle(lcd)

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
    print("렌치 판정 결과 대기 중... (UDP 6101, Ctrl+C 종료)")

    current = STATE_IDLE
    try:
        while True:
            try:
                data, addr = sock.recvfrom(64)
            except OSError:
                sock.sendto(b"HELLO", pc)
                continue

            if len(data) != 10 or data[:2] != b"WR":
                continue

            # 왕복 지연 측정용 메아리 즉시 회신
            sock.sendto(data, addr)

            new_state = data[2]
            prob_pct = data[3]
            if new_state != current:
                current = new_state
                if current == STATE_WRENCH:
                    draw_wrench(lcd)
                    print(f"[화면 변경] WRENCH (렌치돌리기) | 확신도 {prob_pct}%")
                else:
                    draw_idle(lcd)
                    print(f"[화면 변경] IDLE (대기) | 확신도 {prob_pct}%")
                led.toggle()
    except KeyboardInterrupt:
        pass
    finally:
        led.off()
        lcd.fill(BLACK)
        lcd.bl(0)
        sock.close()
        print("수신 종료")


if __name__ == "__main__":
    main()
