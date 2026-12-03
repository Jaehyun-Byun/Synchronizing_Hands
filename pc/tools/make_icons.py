# 보조자 Pico 화면에 띄울 그림을 노트북에서 만든다 → pico/lib/icons.py
#   그림을 240×240 칸에 도형(손가락 = 둥근 막대, 손바닥 = 둥근 네모, 동그라미 = 고리)으로 그리고,
#   각 줄에서 색칠된 구간(시작 x, 길이)만 뽑아 저장한다. Pico는 그 구간만 칠하면 돼서 빠르다.
#   뒤에 그린 도형 둘레에는 얇은 검은 틈을 둬서 손가락끼리 구분되게 한다.
#
# 실행: uv run python pc/tools/make_icons.py   (만든 뒤 pico/lib/icons.py를 보조자 Pico에 cp)
from pathlib import Path

W = 240
GAP = 2.2                                   # 도형 사이 검은 틈 (픽셀)


def seg(ax, ay, bx, by, r):                 # 둥근 막대 (손가락)
    def f(x, y, d):
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy)))
        px, py = ax + t * dx - x, ay + t * dy - y
        return px * px + py * py <= (r + d) ** 2
    return f


def box(cx, cy, hx, hy, rad):               # 둥근 네모 (손바닥, 손목)
    def f(x, y, d):
        qx, qy = abs(x - cx) - hx + rad, abs(y - cy) - hy + rad
        return (max(qx, 0) ** 2 + max(qy, 0) ** 2) ** 0.5 + min(max(qx, qy), 0) - rad <= d
    return f


def ring(cx, cy, R, t):                     # 고리 (엄지·검지 동그라미)
    def f(x, y, d):
        return abs(((x - cx) ** 2 + (y - cy) ** 2) ** 0.5 - R) <= t / 2 + d
    return f


OK_HAND = [                                 # 뒤에서 앞 순서
    box(138, 214, 30, 30, 6),               # 손목
    seg(176, 142, 194, 84, 10),             # 소지
    seg(156, 134, 166, 56, 11),             # 약지
    seg(134, 132, 132, 44, 11.5),           # 중지
    box(146, 162, 38, 36, 20),              # 손바닥
    seg(124, 138, 110, 100, 9.5),           # 검지 뿌리
    ring(82, 106, 27, 12),                  # 엄지·검지 동그라미
    seg(128, 182, 102, 136, 11),            # 엄지
]


def render(layers):
    img = [[0] * W for _ in range(W)]
    for f in layers:
        for y in range(W):
            for x in range(W):
                if f(x, y, GAP):
                    img[y][x] = 1 if f(x, y, 0) else 0
    return img


def spans(img):
    out = bytearray()
    for y, row in enumerate(img):
        x = 0
        while x < W:
            if row[x]:
                s = x
                while x < W and row[x]:
                    x += 1
                out += bytes((y, s, x - s))
            else:
                x += 1
    return bytes(out)


if __name__ == "__main__":
    data = spans(render(OK_HAND))
    dst = Path(__file__).resolve().parents[2] / "pico" / "lib" / "icons.py"
    dst.write_text(
        "# 화면 그림 데이터. pc/tools/make_icons.py가 만든 파일이라 직접 고치지 않는다.\n"
        "# 3바이트씩 (줄 y, 시작 x, 길이): 그 구간을 칠하면 그림이 된다.\n"
        f"OK_HAND = {data!r}\n", encoding="utf-8")
    print(f"{dst} 저장: OK_HAND 구간 {len(data) // 3}개")
