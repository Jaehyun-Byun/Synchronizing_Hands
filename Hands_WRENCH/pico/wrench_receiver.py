# Hands_WRENCH — 보조자 Pico WH 원형 화면(GC9A01) + LED 수신기 ('WR' 10B, UDP 6101)
#
# 실행 (프로젝트 루트에서):
#   uv run mpremote connect id:E6635C08CB332D2E run Hands_WRENCH/pico/wrench_receiver.py
#
# 출력 (원형 LCD 가 없어도 보드 LED · GP15 외장 LED 로 바로 동작 확인 가능):
#   - STATE_WRENCH (1) : 보드 LED ON + GP15 외장 LED ON + GC9A01 렌치 아이콘
#   - STATE_IDLE   (0) : 보드 LED OFF + GP15 외장 LED OFF + GC9A01 대기 링
#   - 연결 끊김    (2) : 보드 LED OFF + GP15 외장 LED OFF + GC9A01 회색 X

import math
import socket
import time
from machine import SPI, Pin

import config
import wifi

PORT = 6101
FIND_PORT = 6002
EXT_LED_PIN = 15          # 선택 외장 LED 핀 (물리 20번, GC9A01 GP8~13 과 안 겹침)
STATE_IDLE = 0
STATE_WRENCH = 1
SCREEN_STALE = 2          # 화면 전용: 연결 끊김 (회색)
FLAG_STALE = 0x01         # 허브가 '센서 신호 끊김'을 알릴 때 (WR 의 flags 바이트)
STALE_MS = 1500           # 이만큼 결과가 안 오면 허브·Wi-Fi 가 끊긴 것으로 보고 스스로 회색 화면

LCD_SPI_ID = 1
LCD_SCK, LCD_MOSI, LCD_DC, LCD_CS, LCD_RST, LCD_BL = 10, 11, 8, 9, 12, 13
W = H = 240


def rgb(r, g, b):
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


BLACK = 0x0000
WHITE = 0xFFFF
GRAY = rgb(95, 105, 120)
DARK_GRAY = rgb(45, 52, 64)
GREEN = rgb(20, 184, 166)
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
        self.spi = SPI(LCD_SPI_ID, baudrate=baud, polarity=0, phase=0, sck=Pin(LCD_SCK), mosi=Pin(LCD_MOSI))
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
            self.circle(x0 + (x1 - x0) * i // steps, y0 + (y1 - y0) * i // steps, r, color)


def draw_idle(lcd):
    lcd.ring(120, 120, 118, 106, GRAY)
    lcd.circle(120, 120, 96, BLACK)
    lcd.ring(120, 120, 34, 28, DARK_GRAY)
    lcd.circle(120, 120, 12, GRAY)


def draw_wrench(lcd):
    lcd.ring(120, 120, 118, 106, GREEN)
    lcd.circle(120, 120, 96, BLACK)
    cx, cy, rad = 112, 114, 58
    for deg in range(-150, -25, 5):
        a = math.radians(deg)
        lcd.circle(cx + int(rad * math.cos(a)), cy + int(rad * math.sin(a)), 5, BLUE)
    lcd.thick_line(156, 78, 168, 92, 4, BLUE)
    lcd.thick_line(174, 76, 168, 92, 4, BLUE)
    lcd.thick_line(106, 118, 162, 174, 11, SILVER)
    lcd.circle(162, 174, 13, WHITE)
    lcd.circle(162, 174, 5, BLACK)
    lcd.circle(100, 112, 26, SILVER)
    lcd.circle(100, 112, 14, DARK_GRAY)
    lcd.circle(100, 112, 7, BLACK)


def draw_stale(lcd):
    """연결 끊김: 어두운 테두리 + 회색 X (웹 작업대 미리보기와 같은 그림)."""
    lcd.ring(120, 120, 118, 106, DARK_GRAY)
    lcd.circle(120, 120, 96, BLACK)
    lcd.thick_line(96, 96, 144, 144, 7, GRAY)
    lcd.thick_line(144, 96, 96, 144, 7, GRAY)


DRAW = {STATE_IDLE: draw_idle, STATE_WRENCH: draw_wrench, SCREEN_STALE: draw_stale}
NAMES = {STATE_IDLE: "IDLE (LED OFF)", STATE_WRENCH: "WRENCH (LED ON!)", SCREEN_STALE: "연결 끊김 (LED OFF)"}


def find_pc_smart(wlan, led):
    """브로드캐스트 + config.PC_IP 유니캐스트를 함께 써서 공유기/핫스팟에서도 노트북을 확실히 찾는다."""
    ip, mask = wlan.ifconfig()[:2]
    bcast = ".".join(str(int(a) | (255 - int(m))) for a, m in zip(ip.split("."), mask.split(".")))
    fallback_ip = getattr(config, "PC_IP", "")
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if hasattr(socket, "SO_BROADCAST"):
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
    s.settimeout(0.5)
    print(f"노트북 허브 찾는 중... (UDP {FIND_PORT} 브로드캐스트 {bcast} + 직접 {fallback_ip})")
    try:
        while True:
            led.toggle()
            try:
                s.sendto(b"SH?", (bcast, FIND_PORT))
            except OSError:
                pass
            if fallback_ip:
                try:
                    s.sendto(b"SH?", (fallback_ip, FIND_PORT))
                except OSError:
                    pass
            try:
                data, addr = s.recvfrom(16)
            except OSError:
                continue
            if data == b"SH!":
                print("노트북 허브 찾음:", addr[0])
                return addr[0]
    finally:
        s.close()


def apply_led(led, ext_led, state):
    on = 1 if state == STATE_WRENCH else 0
    led.value(on)
    ext_led.value(on)


def main():
    time.sleep_ms(200)
    led = Pin("LED", Pin.OUT)
    ext_led = Pin(EXT_LED_PIN, Pin.OUT, value=0)
    led.off()
    lcd = None
    try:
        lcd = GC9A01()
        lcd.fill(BLACK)
        draw_idle(lcd)
    except Exception as e:
        print("GC9A01 초기화 건너뜀 (LED 단독 모드로 계속):", e)

    while True:
        try:
            wlan = wifi.connect(15)
            break
        except Exception as e:
            print("Wi-Fi 재시도:", e)
            led.toggle()
            time.sleep(2)

    pc = (find_pc_smart(wlan, led), PORT)
    apply_led(led, ext_led, STATE_IDLE)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("0.0.0.0", PORT))
    sock.settimeout(0.5)
    sock.sendto(b"HELLO", pc)
    print("Hands_WRENCH 보조자 수신 대기 중... (UDP 6101 · 보드 LED + GP15 LED + GC9A01)")

    screen = STATE_IDLE
    last_rx = last_hello = time.ticks_ms()
    try:
        while True:
            try:
                data, addr = sock.recvfrom(64)
            except OSError:
                data = None
            now = time.ticks_ms()
            if data is None or len(data) != 10 or data[:2] != b"WR":
                # 결과가 안 온다: 허브가 꺼졌거나 Wi-Fi 가 끊김 → 1.5초 뒤 회색 + LED OFF, 1초마다 HELLO 재전송
                if time.ticks_diff(now, last_rx) > STALE_MS and screen != SCREEN_STALE:
                    screen = SCREEN_STALE
                    apply_led(led, ext_led, screen)
                    if lcd is not None:
                        draw_stale(lcd)
                    print("[상태 변경] 연결 끊김 (결과가 1.5초 넘게 안 옴) → LED OFF")
                if time.ticks_diff(now, last_hello) > 1000:
                    sock.sendto(b"HELLO", pc)
                    last_hello = now
                continue
            last_rx = now
            sock.sendto(data, addr)  # RTT echo
            state, prob_pct, flags = data[2], data[3], data[5]
            new = SCREEN_STALE if flags & FLAG_STALE else state
            if new != screen and new in DRAW:
                screen = new
                apply_led(led, ext_led, screen)
                if lcd is not None:
                    DRAW[screen](lcd)
                print(f"[상태 변경] {NAMES[screen]} | 확신도 {prob_pct}%")
    except KeyboardInterrupt:
        pass
    finally:
        led.off()
        ext_led.off()
        if lcd is not None:
            lcd.fill(BLACK)
            lcd.bl(0)
        sock.close()


if __name__ == "__main__":
    main()
