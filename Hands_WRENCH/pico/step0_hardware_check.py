# Hands_WRENCH [Step 0] — 숙련자 Pico 2 WH 16채널 배선 단독 점검 (USB 시리얼, Wi-Fi 불필요)
#
# 실행 (프로젝트 루트에서):
#   uv run mpremote run Hands_WRENCH/pico/step0_hardware_check.py

import time
from machine import ADC, I2C, SPI, Pin

SINGLE_MCP3008 = True  # True: MCP3008 1개 (GP17: CH0~3 팔뚝 FMG, CH4~7 손끝 엄·검·중·소)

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

tx = bytearray(b"\x01\x00\x00")
rx = bytearray(3)
imu_buf = bytearray(14)


def read_mcp(cs, ch):
    tx[1] = (8 | ch) << 4
    cs(0)
    spi.write_readinto(tx, rx)
    cs(1)
    return ((rx[1] & 3) << 8) | rx[2]


def signed16(hi, lo):
    v = (hi << 8) | lo
    return v - 65536 if v > 32767 else v


def bar(val, vmax, width=4):
    n = int(min(vmax, max(0, val)) * width / vmax)
    return "#" * n + "." * (width - n)


found = i2c.scan()
imu_ok = IMU_ADDR in found
print("=" * 76)
print("[Hands_WRENCH Step 0] 16채널 하드웨어 배선 점검")
print("  MCP3008 :", "1개 (GP17: CH0~3 FMG, CH4~7 손끝)" if SINGLE_MCP3008 else "2개")
print("  I2C 스캔:", [hex(a) for a in found], "-> IMU", "연결됨 ✓" if imu_ok else "미연결 ✗")
print("=" * 76)

if imu_ok:
    i2c.writeto_mem(IMU_ADDR, 0x6B, b"\x00")
    i2c.writeto_mem(IMU_ADDR, 0x1B, b"\x08")  # ±500 deg/s
    i2c.writeto_mem(IMU_ADDR, 0x1C, b"\x08")  # ±4 g

try:
    while True:
        e1_min = e2_min = 4095
        e1_max = e2_max = 0
        for _ in range(20):
            v1 = adc1.read_u16() >> 4
            v2 = adc2.read_u16() >> 4
            if v1 < e1_min: e1_min = v1
            if v1 > e1_max: e1_max = v1
            if v2 < e2_min: e2_min = v2
            if v2 > e2_max: e2_max = v2
            time.sleep_us(500)

        fmg = [read_mcp(cs_main, ch) for ch in range(4)]
        tip = [read_mcp(cs_main, ch) for ch in (4, 5, 6, 7)] if SINGLE_MCP3008 else [read_mcp(cs_hand, ch) for ch in (0, 1, 2, 4)]

        if imu_ok:
            try:
                i2c.readfrom_mem_into(IMU_ADDR, 0x3B, imu_buf)
                ax = signed16(imu_buf[0], imu_buf[1]) / 8192.0
                ay = signed16(imu_buf[2], imu_buf[3]) / 8192.0
                az = signed16(imu_buf[4], imu_buf[5]) / 8192.0
                gx = signed16(imu_buf[8], imu_buf[9]) / 65.5
                gy = signed16(imu_buf[10], imu_buf[11]) / 65.5
                gz = signed16(imu_buf[12], imu_buf[13]) / 65.5
                imu_str = f"ACC({ax:+.2f},{ay:+.2f},{az:+.2f})g GYRO({gx:+6.1f},{gy:+6.1f},{gz:+6.1f})dps"
            except OSError:
                imu_str = "IMU 읽기 오류"
        else:
            imu_str = "IMU 없음"

        print(
            f"EMGpp[{e1_max - e1_min:4d},{e2_max - e2_min:4d}] | "
            f"FMG[{fmg[0]:4d},{fmg[1]:4d},{fmg[2]:4d},{fmg[3]:4d}] | "
            f"TIP(T:{tip[0]:4d} {bar(tip[0], 900)} I:{tip[1]:4d} {bar(tip[1], 900)} "
            f"M:{tip[2]:4d} {bar(tip[2], 900)} P:{tip[3]:4d} {bar(tip[3], 900)}) | {imu_str}"
        )
        time.sleep_ms(200)
except KeyboardInterrupt:
    print("\n하드웨어 점검 종료")
