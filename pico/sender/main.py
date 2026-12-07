# 숙련자 Pico 펌웨어 (송신): 센서를 읽어 노트북으로 보낸다
#
# 핵심 확인: Pico 하나가 "근전도 1kHz 수집 + 압력 14채널·IMU 100Hz 수집 + 1초 50번 Wi-Fi 전송"을
#           동시에 빠짐없이 해낼 수 있나. 센서가 없어도 읽기·전송 작업량은 실제와 같다.
#
# 구조: 코어 2개를 나눠 쓴다.
#   코어1 = 수집 전담. 1ms마다 근전도 2개 + 느린 센서 일부를 읽어 0.02초치(패킷 1개)를 채운다.
#   코어0 = 전송 전담. 다 찬 패킷을 Wi-Fi로 보내고, 5초마다 상태를 출력한다.
#
# 패킷 (170바이트, 0.02초마다): 모두 16비트 칸 85개
#   [0] 'SH'  [1] 버전|장치  [2] 순번  [3..4] Pico 시각(ms)
#   [5..44]   근전도 20샘플 × 2채널 (번갈아: emg1, emg2, emg1, ...)
#   [45..84]  느린 센서 2프레임 × (밴드 FSR 8 + 손 FSR 6 + IMU 6)
#
# 실행: uv run mpremote run pico/sender/main.py   (먼저 lib/의 config, wifi, pins를 Pico에 넣어 둔다)
import _thread
import socket
import time
from array import array

from machine import ADC, I2C, SPI, Pin, freq

import pins
import wifi

PORT = 6000
DEVICE_ID = 1
VERSION = 1
RUN_SECONDS = 0           # 0이면 계속 돈다 (시험할 때만 60 등으로 바꿔 몇 초 뒤 멈추게)
SLOT_US = 1000            # 1ms마다 한 칸 = 근전도 1kHz
LATE_US = 300             # 예정보다 0.3ms 넘게 늦으면 "늦음"으로 센다
IMU_FAKE_US = 350         # IMU가 없을 때 읽기 시간을 흉내 냄

# ---------- 장치 준비 ----------
adc1, adc2 = ADC(pins.EMG1), ADC(pins.EMG2)
adc_fsr = ADC(pins.FSR_PINCH)           # 임시: 엄지 끝 FSR 1개 (MCP3008 오기 전)
spi = SPI(pins.SPI_ID, baudrate=1_000_000, sck=Pin(pins.SCK), mosi=Pin(pins.MOSI), miso=Pin(pins.MISO))
cs_band = Pin(pins.CS_BAND, Pin.OUT, value=1)
cs_hand = Pin(pins.CS_HAND, Pin.OUT, value=1)
i2c = I2C(pins.I2C_ID, sda=Pin(pins.SDA), scl=Pin(pins.SCL), freq=400_000)

imu_ok = pins.IMU_ADDR in i2c.scan()
if imu_ok:
    i2c.writeto_mem(pins.IMU_ADDR, 0x6B, b"\x00")   # 깨우기
    i2c.writeto_mem(pins.IMU_ADDR, 0x1B, b"\x08")   # 자이로 ±500°/s
    i2c.writeto_mem(pins.IMU_ADDR, 0x1C, b"\x08")   # 가속도 ±4g

# 미리 만들어 둔 그릇들 (코어1이 수집 중에 새 메모리를 만들지 않게)
packets = (array("H", bytes(170)), array("H", bytes(170)))
for p in packets:
    p[0] = 0x4853                       # 'S','H'
    p[1] = VERSION | (DEVICE_ID << 8)
bufs = (bytearray(b"\x01\x00\x00"), bytearray(3), bytearray(14))   # SPI 보내기·받기, IMU 받기

# 두 코어가 같이 보는 값. 코어1은 전역 변수를 못 찾는 경우가 있어(mpremote run),
# 숫자 배열 하나에 모아 인자로 넘긴다.
READY, RUNNING, LATE_N, LATE_MAX, WORK_MAX, OVERRUNS = range(6)
state = array("i", [-1, 1, 0, 0, 0, 0])
#   READY     보낼 준비가 된 패킷 번호 (없으면 -1)
#   RUNNING   0이 되면 코어1 멈춤
#   LATE_N    1ms 박자를 0.3ms 넘게 놓친 횟수
#   LATE_MAX  가장 많이 늦은 시간(us)
#   WORK_MAX  한 칸에서 일한 가장 긴 시간(us). 1000에 가까우면 여유 없음
#   OVERRUNS  코어0이 못 보내서 덮어쓴 패킷 수


def sampler(state, packets, adc1, adc2, adc_fsr, spi, cs_band, cs_hand, i2c, imu_addr, imu_ok, bufs,
            slot_us, late_us, imu_fake_us):
    """코어1: 1ms 칸마다 근전도 2개 + 느린 센서 조금씩. 20칸이 차면 패킷 하나 완성.
    필요한 것은 전부 인자로 받는다 (전역 변수 안 씀)."""
    import time
    ticks_us, ticks_diff, ticks_add, ticks_ms = time.ticks_us, time.ticks_diff, time.ticks_add, time.ticks_ms
    tx, rx, b = bufs

    def mcp(cs, ch):                                    # MCP3008 한 채널 읽기 (0~1023)
        tx[1] = (8 | ch) << 4
        cs(0)
        spi.write_readinto(tx, rx)
        cs(1)
        return ((rx[1] & 3) << 8) | rx[2]

    w, seq, i = 0, 0, 0
    p = packets[0]
    next_t = ticks_add(ticks_us(), slot_us)
    while state[1]:
        while ticks_diff(next_t, ticks_us()) > 0:       # 다음 칸 시각까지 기다림
            pass
        start = ticks_us()
        late = ticks_diff(start, next_t)
        if late > state[3]:
            state[3] = late
        if late > late_us:
            state[2] += 1

        p[5 + 2 * i] = adc1.read_u16() >> 4             # 근전도 (12비트)
        p[6 + 2 * i] = adc2.read_u16() >> 4

        # 느린 센서는 10칸(10ms)에 걸쳐 나눠 읽는다 → 한 칸에 일이 몰리지 않게
        j, base = i % 10, 45 + (i // 10) * 20
        if j < 4:                                       # 밴드 FSR 2개씩
            p[base + 2 * j] = mcp(cs_band, 2 * j)
            p[base + 2 * j + 1] = mcp(cs_band, 2 * j + 1)
        elif j < 7:                                     # 손 FSR 2개씩
            c = 2 * (j - 4)
            p[base + 8 + c] = mcp(cs_hand, c)
            p[base + 9 + c] = mcp(cs_hand, c + 1)
        elif j == 7:                                    # IMU
            k = base + 14
            if imu_ok:
                try:
                    i2c.readfrom_mem_into(imu_addr, 0x3B, b)
                    p[k] = (b[0] << 8) | b[1]           # 가속도 x, y, z
                    p[k + 1] = (b[2] << 8) | b[3]
                    p[k + 2] = (b[4] << 8) | b[5]
                    p[k + 3] = (b[8] << 8) | b[9]       # 자이로 x, y, z (6~7은 온도라 건너뜀)
                    p[k + 4] = (b[10] << 8) | b[11]
                    p[k + 5] = (b[12] << 8) | b[13]
                except OSError:                         # 보드 뒤집을 때 순간 접촉 불량으로 코어1이 죽지 않게
                    pass
            else:                                       # 없으면 읽는 시간만 흉내
                t = ticks_us()
                while ticks_diff(ticks_us(), t) < imu_fake_us:
                    pass
        elif j == 8:                                    # 임시: GP28 FSR → 엄지 칸 (0~1023, MCP3008과 같은 크기)
            p[base + 8] = adc_fsr.read_u16() >> 6

        i += 1
        if i == 20:                                     # 패킷 완성
            t = ticks_ms()
            p[2] = seq
            p[3] = t & 0xFFFF
            p[4] = (t >> 16) & 0xFFFF
            if state[0] != -1:
                state[5] += 1
            state[0] = w
            w ^= 1
            p = packets[w]
            seq = (seq + 1) & 0xFFFF
            i = 0

        work = ticks_diff(ticks_us(), start)
        if work > state[4]:
            state[4] = work
        next_t = ticks_add(next_t, slot_us)


# ---------- 코어0: Wi-Fi 연결 후 전송 ----------
print("CPU", freq() // 1_000_000, "MHz | IMU", "있음" if imu_ok else "없음(시간만 흉내)")
wlan = wifi.connect()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
addr = (wifi.find_pc(wlan), PORT)

_thread.start_new_thread(sampler, (state, packets, adc1, adc2, adc_fsr, spi, cs_band, cs_hand, i2c,
                                   pins.IMU_ADDR, imu_ok, bufs, SLOT_US, LATE_US, IMU_FAKE_US))
sent = send_err = 0
t0 = report = time.ticks_ms()
print("수집·전송 시작. 5초마다 상태 출력 (Ctrl+C로 멈춤)")
try:
    while True:
        r = state[READY]
        if r != -1:
            try:
                sock.sendto(packets[r], addr)
                sent += 1
            except OSError:
                send_err += 1
            state[READY] = -1
        now = time.ticks_ms()
        if time.ticks_diff(now, report) >= 5000:
            print(f"보냄 {sent} | 보내기 실패 {send_err} | 덮어씀 {state[OVERRUNS]} | "
                  f"늦은 칸 {state[LATE_N]} | 최대 늦음 {state[LATE_MAX]}us | 칸당 최대 일 {state[WORK_MAX]}us")
            state[LATE_MAX] = 0
            state[WORK_MAX] = 0
            report = now
        if RUN_SECONDS and time.ticks_diff(now, t0) >= RUN_SECONDS * 1000:
            break
except KeyboardInterrupt:
    pass
finally:
    state[RUNNING] = 0                  # 코어1도 멈추게
    time.sleep_ms(50)
    print("끝")

