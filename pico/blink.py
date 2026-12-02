# Pico W 보드의 LED를 0.5초마다 깜빡인다.
from machine import Pin
from time import sleep

led = Pin("LED", Pin.OUT)   # Pico W의 보드 LED는 이름 "LED"로 부른다

for i in range(10):
    led.toggle()            # 켜져 있으면 끄고, 꺼져 있으면 켠다
    print("깜빡", i + 1)     # 노트북 터미널에 보임
    sleep(0.5)

led.off()
print("끝")
