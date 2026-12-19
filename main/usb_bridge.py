"""ESP32가 USB 시리얼로 보내는 'E2' 패킷을 허브(UDP 6100)로 넘긴다.

실행:  uv run --with pyserial python -m main.usb_bridge
"""
import socket
import sys
import time

import serial
from serial.tools import list_ports

HEADER = b"E2\x01\x01"
SIZE = 154


def find_port() -> str | None:
    """CH340/CP210x USB 시리얼 포트를 찾는다 (블루투스 COM 포트는 제외)."""
    for p in list_ports.comports():
        if p.vid in (0x1A86, 0x10C4):
            return p.device
    return None


def forward(port: str, sock: socket.socket) -> None:
    ser = serial.Serial()
    ser.port, ser.baudrate, ser.timeout = port, 115200, 0.05
    ser.dtr = ser.rts = False  # 포트를 열 때 보드가 리셋되지 않게
    ser.open()
    buf = bytearray()
    count, last = 0, time.monotonic()
    print(f"{port} -> 127.0.0.1:6100", flush=True)
    with ser:
        while True:
            buf += ser.read(SIZE)
            while (i := buf.find(HEADER)) >= 0 and len(buf) - i >= SIZE:
                sock.sendto(bytes(buf[i:i + SIZE]), ("127.0.0.1", 6100))
                del buf[:i + SIZE]
                count += 1
            if len(buf) > 4 * SIZE:
                del buf[:-SIZE]
            if time.monotonic() - last >= 5:
                print(f"{count / (time.monotonic() - last):.1f} pkt/s", flush=True)
                count, last = 0, time.monotonic()


def main() -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    waiting = False
    while True:
        port = sys.argv[1] if len(sys.argv) > 1 else find_port()
        try:
            if port is None:
                raise serial.SerialException("보드 없음")
            forward(port, sock)
        except serial.SerialException:
            if not waiting:
                print("ESP32 연결 대기 중 (USB를 꽂으면 자동 연결)", flush=True)
                waiting = True
            time.sleep(1)
        else:
            waiting = False


if __name__ == "__main__":
    main()
