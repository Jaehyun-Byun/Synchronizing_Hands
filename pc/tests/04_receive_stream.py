# 노트북에서 실행: Pico가 보낸 번호를 받아서, 1초마다 받은 개수와 빠진 비율(손실률)을 보여 준다.
# 2초 동안 아무것도 안 오면 한 번의 시험이 끝난 것으로 보고 결과를 정리한다.
import socket
import time

PORT = 6000

sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", PORT))
sock.settimeout(0.5)


def summary(received, first, last):
    sent = last - first + 1                   # 번호 범위로 Pico가 보낸 개수를 추정
    lost = sent - received
    return f"받음 {received} / 보냄 {sent}  (빠짐 {lost}개, 손실률 {lost / sent:.1%})"


print(f"기다리는 중... (포트 {PORT}, 끄려면 Ctrl+C)")
received = first = last = None
this_second, tick, last_arrival = 0, time.time(), 0.0
try:
    while True:
        try:
            data, _ = sock.recvfrom(1024)
            seq = int(data)
            if received is None:              # 새 시험 시작
                received, first, last = 0, seq, seq
                this_second, tick = 0, time.time()
                print("받기 시작")
            received += 1
            this_second += 1
            last = max(last, seq)
            last_arrival = time.time()
        except TimeoutError:
            pass
        except ValueError:                    # 번호가 아닌 메시지는 무시
            continue

        now = time.time()
        if received is not None and now - tick >= 1:
            print(f"  1초 동안 {this_second}개 | 누적 {summary(received, first, last)}")
            this_second, tick = 0, now
        if received is not None and now - last_arrival > 2:
            print("결과:", summary(received, first, last), "\n다시 기다리는 중...")
            received = None
except KeyboardInterrupt:
    print("\n끝")
