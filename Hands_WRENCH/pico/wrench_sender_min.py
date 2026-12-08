# Hands_WRENCH — 숙련자 Pico 최소 배선 실시간 송신기 ('W1' 146B, 50 Hz, UDP 6100)
#
# 현재 배선 전용:
#   - 압력 센서(FSR) : GP28 (ADC2 · 물리 34번) → 'W1' 패킷의 검지 끝(tip[1] / I) 채널로 송신
#   - IMU(MPU-6050)  : SDA = GP26 (물리 31번), SCL = GP27 (물리 32번) [I2C1]
#                      (혹시 물리 26/27번 = GP20/GP21 [I2C0] 에 꽂았어도 자동 감지)
#   - 미연결 채널    : EMG1/2 = 2048(고정), FMG1~4 = 0, 손끝 T/M/P = 0
#                      → 웹 대시보드에서 연결 안 된 채널은 빨간색(미연결), 검지(I)·IMU 만 초록으로 표시
#
# 실행 (프로젝트 루트에서):
#   uv run mpremote connect id:32B869F718D97AF9 run Hands_WRENCH/pico/wrench_sender_min.py
#
# 전원만 꽂아 자동 실행(임베드):
#   uv run mpremote connect id:32B869F718D97AF9 cp Hands_WRENCH/pico/wrench_sender_min.py :main.py

import socket
import time
from array import array
from machine import ADC, I2C, Pin, freq

import config
import wifi

PORT = 6100
FIND_PORT = 6002
DEVICE_ID = 1
VERSION = 1

FSR_PIN = 28        # ADC2 (물리 34번) — GP26/GP27 은 I2C1 IMU 전용이므로 ADC 로 절대 건드리지 않음
TICK_US = 10_000    # 10 ms (= 100 Hz) × 2프레임 = 50 Hz 패킷 송신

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
                i2c.writeto_mem(addr, 0x1B, b"\x08")  # ±500 deg/s (65.5 LSB/dps)
                i2c.writeto_mem(addr, 0x1C, b"\x08")  # ±4 g (8192 LSB/g)
                i2c.writeto_mem(addr, 0x1A, b"\x03")  # 내부 저역 필터 ~44 Hz
                return i2c, addr, label
    return None, None, "없음"


def find_pc_smart(wlan, led):
    """브로드캐스트 + config.PC_IP 유니캐스트를 함께 써서 공유기/핫스팟 환경에서도 노트북을 확실히 찾는다."""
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


def read_fsr(adc):
    # 4회 평균 후 10-bit (0..1023) 스케일 — MCP3008 및 fsr_test.py 와 동일
    s = adc.read_u16() + adc.read_u16() + adc.read_u16() + adc.read_u16()
    return s >> 8


def main():
    time.sleep_ms(200)
    led = Pin("LED", Pin.OUT)
    led.off()

    adc_fsr = ADC(Pin(FSR_PIN))
    i2c, imu_addr, imu_label = init_imu()
    imu_ok = i2c is not None

    print("=" * 72)
    print("Hands_WRENCH 최소 송신기 | CPU", freq() // 1_000_000, "MHz")
    print("  검지 압력(I) : GP28 (ADC2) ✓ | 초기값:", read_fsr(adc_fsr), "/ 1023")
    print("  IMU          :", ("OK ✓ " + imu_label + " @ " + hex(imu_addr)) if imu_ok else "미연결 ✗ (검지 압력만 송신)")
    print("=" * 72)

    while True:
        try:
            wlan = wifi.connect(15)
            break
        except Exception as e:
            print("Wi-Fi 재시도:", e)
            led.toggle()
            time.sleep(2)

    pc_ip = find_pc_smart(wlan, led)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dest = (pc_ip, PORT)

    # 'W1' 146B 패킷 버퍼 (73 × uint16, little-endian)
    pkt = array("H", bytes(146))
    pkt[0] = 0x3157                         # b'W1'
    pkt[1] = VERSION | (DEVICE_ID << 8)
    for k in range(5, 45):                  # 미연결 EMG1/EMG2: 2048 고정 (대시보드 빨간색 미연결 유지, RMS=0)
        pkt[k] = 2048

    imu_buf = bytearray(14)
    seq = 0
    sent = send_err = imu_err = 0
    last_fsr = 0

    ticks_us, ticks_diff, ticks_add, ticks_ms = (
        time.ticks_us, time.ticks_diff, time.ticks_add, time.ticks_ms
    )
    report_t = ticks_ms()
    next_t = ticks_add(ticks_us(), TICK_US)
    led.on()
    print(f"'W1' 50 Hz 스트리밍 시작 → {pc_ip}:{PORT} (Ctrl+C 로 종료)")

    try:
        while True:
            for frame_idx in (0, 1):
                # 10 ms 슬롯 대기
                while ticks_diff(next_t, ticks_us()) > 0:
                    pass
                now_us = ticks_us()
                # 너무 밀렸으면 기준 재정렬 (Wi-Fi 순간 지연 후 몰아치기 방지)
                if ticks_diff(now_us, next_t) > 50_000:
                    next_t = ticks_add(now_us, TICK_US)
                else:
                    next_t = ticks_add(next_t, TICK_US)

                base = 45 + frame_idx * 14
                fsr_val = read_fsr(adc_fsr)
                last_fsr = fsr_val
                # FMG 0..3 = 0, tip[0](엄지 T) = 0, tip[1](검지 I) = GP28, tip[2..3] = 0
                pkt[base + 0] = 0
                pkt[base + 1] = 0
                pkt[base + 2] = 0
                pkt[base + 3] = 0
                pkt[base + 4] = 0
                pkt[base + 5] = fsr_val
                pkt[base + 6] = 0
                pkt[base + 7] = 0

                if imu_ok:
                    k = base + 8
                    try:
                        i2c.readfrom_mem_into(imu_addr, 0x3B, imu_buf)
                        pkt[k]     = (imu_buf[0] << 8) | imu_buf[1]
                        pkt[k + 1] = (imu_buf[2] << 8) | imu_buf[3]
                        pkt[k + 2] = (imu_buf[4] << 8) | imu_buf[5]
                        pkt[k + 3] = (imu_buf[8] << 8) | imu_buf[9]
                        pkt[k + 4] = (imu_buf[10] << 8) | imu_buf[11]
                        pkt[k + 5] = (imu_buf[12] << 8) | imu_buf[13]
                    except OSError:
                        imu_err += 1

            t = ticks_ms()
            pkt[2] = seq
            pkt[3] = t & 0xFFFF
            pkt[4] = (t >> 16) & 0xFFFF
            seq = (seq + 1) & 0xFFFF

            try:
                sock.sendto(pkt, dest)
                sent += 1
            except OSError:
                send_err += 1

            # 압력이 눌리면 보드 LED 를 깜빡여 손으로 바로 확인 가능
            led.value(1 if (last_fsr > 120 or (seq & 0x10) == 0) else 0)

            if ticks_diff(t, report_t) >= 3000:
                print(
                    f"송신 {sent} pkt (실패 {send_err} | IMU오류 {imu_err}) | "
                    f"검지(GP28) 압력={last_fsr:4d}/1023"
                )
                report_t = t
    except KeyboardInterrupt:
        pass
    finally:
        led.off()
        sock.close()
        print("숙련자 송신 종료")


if __name__ == "__main__":
    main()
