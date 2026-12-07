# [실습 0] 숙련자 Pico 2 W — 16채널 센서 배선 점검 (USB 시리얼 전용, Wi-Fi 불필요)
#
# 목적: 본격적인 Wi-Fi 전송·머신러닝 전에 16채널이 모두 살아 있는지 1분 안에 확인한다.
#   - 팔뚝 EMG 2ch : GP26 (굽힘근), GP27 (폄근) -> 힘주면 숫자 변화
#   - 팔뚝 FMG 4ch : MCP3008 CH0~3 -> 팔뚝 쥐면 상승
#   - 손끝 FSR 4ch : 엄지(T), 검지(I), 중지(M), 소지(P) -> 하나씩 눌러 반응 확인
#   - 손목 IMU 6축 : I2C0 (SDA=GP20, SCL=GP21, 0x68) -> 손목 돌리면 gx/gy/gz 급변
#
# 실행 (프로젝트 루트에서):
#   uv run mpremote connect id:32B869F718D97AF9 run Feature_1/Wrench/pico/step0_sensor_check.py

import time
from machine import ADC, I2C, SPI, Pin

# ── MCP3008 배선 모드 선택 ──
# True  : MCP3008 1개만 사용 (CS=GP17 -> CH0~3 팔뚝 FMG, CH4~7 손끝 엄·검·중·소)
# False : MCP3008 2개 사용   (CS=GP17 CH0~3 팔뚝 FMG, CS=GP22 CH0,1,2,4 손끝 엄·검·중·소)
SINGLE_MCP3008 = True

# ── 핀 설정 ──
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


def bar(val, vmax, width=8):
    n = int(min(vmax, max(0, val)) * width / vmax)
    return "#" * n + "." * (width - n)


# IMU 초기화
found = i2c.scan()
imu_ok = IMU_ADDR in found
print("=" * 72)
print("[실습 0] 16채널 센서 배선 점검 시작")
print("  MCP3008 모드 :", "1개 (GP17: CH0~3 FMG, CH4~7 손끝)" if SINGLE_MCP3008 else "2개 (GP17 FMG + GP22 손끝)")
print("  I2C 스캔     :", [hex(a) for a in found], "-> IMU", "연결됨 ✓" if imu_ok else "미연결 ✗ (SDA=GP20, SCL=GP21 확인)")
print("=" * 72)

if imu_ok:
    i2c.writeto_mem(IMU_ADDR, 0x6B, b"\x00")  # 절전 해제
    i2c.writeto_mem(IMU_ADDR, 0x1B, b"\x08")  # 자이로 ±500°/s (65.5 LSB/dps)
    i2c.writeto_mem(IMU_ADDR, 0x1C, b"\x08")  # 가속도 ±4g (8192 LSB/g)

print("손끝(엄·검·중·소)을 하나씩 눌러 보고, 주먹을 쥐고, 손목을 돌려 보세요. (Ctrl+C 종료)\n")

try:
    while True:
        # EMG: 20회 빠르게 읽어 진폭(피크-투-피크)과 평균 확인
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
        e1_pp = e1_max - e1_min
        e2_pp = e2_max - e2_min

        # FMG 4ch + 손끝 FSR 4ch
        fmg = [read_mcp(cs_main, ch) for ch in range(4)]
        if SINGLE_MCP3008:
            tip = [read_mcp(cs_main, ch) for ch in (4, 5, 6, 7)]
        else:
            tip = [read_mcp(cs_hand, ch) for ch in (0, 1, 2, 4)]

        # IMU 6축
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
                imu_str = "IMU 읽기 오류 (배선 흔들림)"
        else:
            imu_str = "IMU 없음"

        print(
            f"EMGpp[{e1_pp:4d},{e2_pp:4d}] | "
            f"FMG[{fmg[0]:4d},{fmg[1]:4d},{fmg[2]:4d},{fmg[3]:4d}] | "
            f"TIP(T:{tip[0]:4d} {bar(tip[0],900,4)} I:{tip[1]:4d} {bar(tip[1],900,4)} "
            f"M:{tip[2]:4d} {bar(tip[2],900,4)} P:{tip[3]:4d} {bar(tip[3],900,4)}) | "
            f"{imu_str}"
        )
        time.sleep_ms(200)
except KeyboardInterrupt:
    print("\n점검 종료")
