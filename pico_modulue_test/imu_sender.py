# IMU 단독 송신 테스트 (숙련자 Pico 2 W: 32B869F718D97AF9)
# MPU-6050 가속도(x, y, z)만 읽어서 Wi-Fi(UDP 6000)로 노트북(imu_relay.py)에 보낸다.
#
# 배선 (pico/lib/pins.py 기준):
#   VCC -> 3V3  (36번 핀)
#   GND -> GND  (38번 핀)
#   SDA -> GP20 (26번 핀)
#   SCL -> GP21 (27번 핀)
#
# 실행 (프로젝트 폴더에서):
#   uv run mpremote connect id:32B869F718D97AF9 run pico_modulue_test/imu_sender.py

import socket
import struct
import time
from machine import I2C, Pin

import wifi

PORT = 6000
I2C_ID = 0
SDA_PIN = 20
SCL_PIN = 21
ONE_G = 8192.0  # ±4g 설정 기준 1g = 8192


def init_imu():
    i2c = I2C(I2C_ID, sda=Pin(SDA_PIN), scl=Pin(SCL_PIN), freq=400_000)
    found = i2c.scan()
    if 0x68 in found:
        addr = 0x68
    elif 0x69 in found:
        addr = 0x69
    else:
        raise RuntimeError(
            "IMU(MPU-6050)를 못 찾음! I2C 스캔 결과: "
            + str([hex(x) for x in found])
            + " (SDA=GP20, SCL=GP21, 3V3, GND 배선 확인)"
        )

    i2c.writeto_mem(addr, 0x6B, b"\x00")  # 잠 깨우기
    time.sleep_ms(20)
    i2c.writeto_mem(addr, 0x1C, b"\x08")  # 가속도 ±4g (1g = 8192)
    print("IMU 찾음:", hex(addr))
    return i2c, addr


def main():
    time.sleep_ms(200)  # 전원 인가 직후 안정화 대기
    led = Pin("LED", Pin.OUT)
    led.on()

    i2c, imu_addr = init_imu()
    while True:
        try:
            wlan = wifi.connect(15)
            break
        except Exception as e:
            print("Wi-Fi 재시도:", e)
            led.toggle()
            time.sleep(2)
    pc_ip = wifi.find_pc(wlan)

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    dest = (pc_ip, PORT)
    buf = bytearray(6)
    last_print = time.ticks_ms()

    print("IMU 전송 시작 ->", dest, "(Ctrl+C로 멈춤)")
    try:
        while True:
            try:
                i2c.readfrom_mem_into(imu_addr, 0x3B, buf)
                ax, ay, az = struct.unpack(">hhh", buf)
                sock.sendto(struct.pack("<2shhh", b"IM", ax, ay, az), dest)
            except OSError:
                time.sleep_ms(50)
                continue

            now = time.ticks_ms()
            if time.ticks_diff(now, last_print) >= 500:
                last_print = now
                led.toggle()
                print(
                    "IMU (g): x={:+.2f} y={:+.2f} z={:+.2f}".format(
                        ax / ONE_G, ay / ONE_G, az / ONE_G
                    )
                )
            time.sleep_ms(50)  # 초당 20회 전송
    except KeyboardInterrupt:
        pass
    finally:
        led.off()
        sock.close()
        print("끝")


if __name__ == "__main__":
    main()
