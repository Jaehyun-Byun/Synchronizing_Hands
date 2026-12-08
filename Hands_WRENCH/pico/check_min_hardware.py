# Hands_WRENCH — 최소 배선(GP28 압력 + SCL=GP27 / SDA=GP26 IMU) 단독 배선 점검 (USB 시리얼, Wi-Fi 불필요)
#
# 실행 (프로젝트 루트에서):
#   uv run mpremote connect id:32B869F718D97AF9 run Hands_WRENCH/pico/check_min_hardware.py
#   (Pico 1대만 꽂혔으면 connect id:... 생략 가능)
#
# 배선:
#   [압력 센서 FSR]  3V3(36번) ─ FSR ─ GP28(34번) ─ 10kΩ ─ GND(33/38번)
#   [IMU MPU-6050]   VCC → 3V3(36번), GND → GND(38번), SDA → GP26(31번), SCL → GP27(32번)
#                    (혹시 보드 물리 핀 26/27 = GP20/GP21 에 꽂았더라도 자동 탐색)

import time
from machine import ADC, I2C, Pin

FSR_PIN = 28  # ADC2 (물리 34번 핀)

# 우선순위: 1) 사용자 지정 GP26/GP27 (I2C1)  2) 물리 26/27번 핀 GP20/GP21 (I2C0) 자동 폴백
I2C_CANDIDATES = (
    (1, 26, 27, 400_000, "I2C1 (SDA=GP26, SCL=GP27, 400kHz)"),
    (1, 26, 27, 100_000, "I2C1 (SDA=GP26, SCL=GP27, 100kHz)"),
    (0, 20, 21, 400_000, "I2C0 (SDA=GP20/물리26, SCL=GP21/물리27, 400kHz)"),
    (0, 20, 21, 100_000, "I2C0 (SDA=GP20/물리26, SCL=GP21/물리27, 100kHz)"),
)


def init_imu():
    for bus_id, sda_pin, scl_pin, freq_hz, label in I2C_CANDIDATES:
        try:
            i2c = I2C(bus_id, sda=Pin(sda_pin), scl=Pin(scl_pin), freq=freq_hz)
            found = i2c.scan()
        except Exception:
            continue
        for addr in (0x68, 0x69):
            if addr in found:
                i2c.writeto_mem(addr, 0x6B, b"\x00")  # 잠 깨우기
                time.sleep_ms(20)
                i2c.writeto_mem(addr, 0x1B, b"\x08")  # ±500 deg/s
                i2c.writeto_mem(addr, 0x1C, b"\x08")  # ±4 g
                i2c.writeto_mem(addr, 0x1A, b"\x03")  # DLPF ~44 Hz
                try:
                    who = i2c.readfrom_mem(addr, 0x75, 1)[0]
                except OSError:
                    who = 0
                return i2c, addr, label, who
    return None, None, "미발견", 0


def read_fsr(adc, samples=8):
    total = 0
    for _ in range(samples):
        total += adc.read_u16()
    return (total // samples) >> 6  # 0 ~ 1023


def signed16(hi, lo):
    v = (hi << 8) | lo
    return v - 65536 if v > 32767 else v


def bar(val, vmax=1023, width=12):
    n = int(min(vmax, max(0, val)) * width / vmax)
    return "#" * n + "." * (width - n)


def main():
    time.sleep_ms(150)
    led = Pin("LED", Pin.OUT)
    adc_fsr = ADC(Pin(FSR_PIN))
    i2c, imu_addr, imu_label, who = init_imu()

    print("=" * 78)
    print("[Hands_WRENCH 최소 배선 점검] 검지(GP28) 압력 + GP26(SDA)/GP27(SCL) IMU")
    print("  검지 FSR : GP28 (ADC2 · 물리 34번 핀)")
    if i2c is not None:
        print("  IMU 연결 : OK ✓ |", imu_label, "| 주소:", hex(imu_addr), "| WHO_AM_I:", hex(who))
    else:
        print("  IMU 연결 : 미연결 ✗ (SDA=GP26, SCL=GP27, 3V3, GND 배선 확인)")
    print("=" * 78)

    v0 = read_fsr(adc_fsr, 16)
    if v0 > 800:
        print("[주의] GP28 압력 시작 값이 높음(", v0, ") → 10kΩ 풀다운 저항의 GND 연결 확인")
    elif v0 > 120:
        print("[주의] GP28 압력 시작 값이 다소 높음(", v0, ") → 센서가 눌려 있거나 접촉 확인")

    buf = bytearray(14)
    try:
        while True:
            fsr = read_fsr(adc_fsr)
            led.value(1 if fsr > 120 else 0)
            if i2c is not None:
                try:
                    i2c.readfrom_mem_into(imu_addr, 0x3B, buf)
                    ax = signed16(buf[0], buf[1]) / 8192.0
                    ay = signed16(buf[2], buf[3]) / 8192.0
                    az = signed16(buf[4], buf[5]) / 8192.0
                    gx = signed16(buf[8], buf[9]) / 65.5
                    gy = signed16(buf[10], buf[11]) / 65.5
                    gz = signed16(buf[12], buf[13]) / 65.5
                    imu_str = (
                        f"ACC({ax:+.2f},{ay:+.2f},{az:+.2f})g "
                        f"GYRO({gx:+6.1f},{gy:+6.1f},{gz:+6.1f})dps"
                    )
                except OSError:
                    imu_str = "IMU 읽기 오류 (선 접촉 확인)"
            else:
                imu_str = "IMU 없음"

            print(f"검지(GP28) 압력: {fsr:4d}/1023 [{bar(fsr)}] | {imu_str}")
            time.sleep_ms(150)
    except KeyboardInterrupt:
        pass
    finally:
        led.off()
        print("\n배선 점검 종료")


if __name__ == "__main__":
    main()
