# Hands_WRENCH — 숙련자 Pico 2 WH 16채널 듀얼코어 Wi-Fi 송신기 ('W1' 146B, 50 Hz)
#
# 실행 (프로젝트 루트에서):
#   uv run mpremote run Hands_WRENCH/pico/wrench_sender.py

import _thread
import socket
import time
from array import array
from machine import ADC, I2C, SPI, Pin, freq

import wifi

SINGLE_MCP3008 = True

PORT = 6100
DEVICE_ID = 1
VERSION = 1
SLOT_US = 1000      # 1 ms 슬롯 -> EMG 1,000 Hz
LATE_US = 300

EMG1_PIN, EMG2_PIN = 26, 27
SPI_ID, SCK_PIN, MOSI_PIN, MISO_PIN = 0, 18, 19, 16
CS_MAIN_PIN = 17
CS_HAND_PIN = 22
I2C_ID, SDA_PIN, SCL_PIN, IMU_ADDR = 0, 20, 21, 0x68

adc1 = ADC(EMG1_PIN)
adc2 = ADC(EMG2_PIN)
spi = SPI(SPI_ID, baudrate=1_000_000, sck=Pin(SCK_PIN), mosi=Pin(MOSI_PIN), miso=Pin(MISO_PIN))
cs_main = Pin(CS_MAIN_PIN, Pin.OUT, value=1)
cs_hand = Pin(CS_HAND_PIN, Pin.OUT, value=1)
i2c = I2C(I2C_ID, sda=Pin(SDA_PIN), scl=Pin(SCL_PIN), freq=400_000)

imu_ok = IMU_ADDR in i2c.scan()
if imu_ok:
    i2c.writeto_mem(IMU_ADDR, 0x6B, b"\x00")
    i2c.writeto_mem(IMU_ADDR, 0x1B, b"\x08")   # ±500 deg/s
    i2c.writeto_mem(IMU_ADDR, 0x1C, b"\x08")   # ±4 g
    i2c.writeto_mem(IMU_ADDR, 0x1A, b"\x03")   # 내부 저역 필터 ~44 Hz: 100 Hz 로 읽을 때 망치 충격·떨림이 접혀 들어오지 않게

packets = (array("H", bytes(146)), array("H", bytes(146)))
for pkt in packets:
    pkt[0] = 0x3157  # b'W1'
    pkt[1] = VERSION | (DEVICE_ID << 8)

bufs = (bytearray(b"\x01\x00\x00"), bytearray(3), bytearray(14))
READY, RUNNING, LATE_N, LATE_MAX, WORK_MAX, OVERRUNS = range(6)
state = array("i", [-1, 1, 0, 0, 0, 0])


def sampler(state, packets, adc1, adc2, spi, cs_main, cs_hand, single_mcp,
            i2c, imu_addr, imu_ok, bufs, slot_us, late_us):
    import time
    ticks_us, ticks_diff, ticks_add, ticks_ms = (
        time.ticks_us, time.ticks_diff, time.ticks_add, time.ticks_ms
    )
    tx, rx, b = bufs

    def mcp(cs, ch):
        tx[1] = (8 | ch) << 4
        cs(0)
        spi.write_readinto(tx, rx)
        cs(1)
        return ((rx[1] & 3) << 8) | rx[2]

    w, seq, i = 0, 0, 0
    p = packets[0]
    next_t = ticks_add(ticks_us(), slot_us)
    while state[1]:
        while ticks_diff(next_t, ticks_us()) > 0:
            pass
        start = ticks_us()
        late = ticks_diff(start, next_t)
        if late > state[3]:
            state[3] = late
        if late > late_us:
            state[2] += 1

        p[5 + 2 * i] = adc1.read_u16() >> 4
        p[6 + 2 * i] = adc2.read_u16() >> 4

        j = i % 10
        base = 45 + (i // 10) * 14
        if j == 0:
            p[base + 0] = mcp(cs_main, 0)
            p[base + 1] = mcp(cs_main, 1)
        elif j == 1:
            p[base + 2] = mcp(cs_main, 2)
            p[base + 3] = mcp(cs_main, 3)
        elif j == 2:
            if single_mcp:
                p[base + 4] = mcp(cs_main, 4)
                p[base + 5] = mcp(cs_main, 5)
            else:
                p[base + 4] = mcp(cs_hand, 0)
                p[base + 5] = mcp(cs_hand, 1)
        elif j == 3:
            if single_mcp:
                p[base + 6] = mcp(cs_main, 6)
                p[base + 7] = mcp(cs_main, 7)
            else:
                p[base + 6] = mcp(cs_hand, 2)
                p[base + 7] = mcp(cs_hand, 4)
        elif j == 4:
            k = base + 8
            if imu_ok:
                try:
                    i2c.readfrom_mem_into(imu_addr, 0x3B, b)
                    p[k]     = (b[0] << 8) | b[1]
                    p[k + 1] = (b[2] << 8) | b[3]
                    p[k + 2] = (b[4] << 8) | b[5]
                    p[k + 3] = (b[8] << 8) | b[9]
                    p[k + 4] = (b[10] << 8) | b[11]
                    p[k + 5] = (b[12] << 8) | b[13]
                except OSError:
                    pass

        i += 1
        if i == 20:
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


print("Hands_WRENCH Sender | CPU", freq() // 1_000_000, "MHz |",
      "MCP3008x1" if SINGLE_MCP3008 else "MCP3008x2", "| IMU", "OK" if imu_ok else "없음")
wlan = wifi.connect()
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
addr = (wifi.find_pc(wlan), PORT)

_thread.start_new_thread(
    sampler,
    (state, packets, adc1, adc2, spi, cs_main, cs_hand, SINGLE_MCP3008,
     i2c, IMU_ADDR, imu_ok, bufs, SLOT_US, LATE_US),
)

sent = send_err = 0
report = time.ticks_ms()
print("16ch 'W1' 스트리밍 시작 (UDP 6100, 50Hz). Ctrl+C로 종료")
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
            print(f"보냄 {sent} | 실패 {send_err} | 덮어씀 {state[OVERRUNS]} | "
                  f"늦은 칸 {state[LATE_N]} | 최대 일 {state[WORK_MAX]}us")
            state[LATE_MAX] = 0
            state[WORK_MAX] = 0
            report = now
except KeyboardInterrupt:
    pass
finally:
    state[RUNNING] = 0
    time.sleep_ms(50)
    sock.close()
    print("송신 종료")
