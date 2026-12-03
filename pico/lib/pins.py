# Pico 핀 배치. 배선이 바뀌면 여기만 고친다. (괄호 안은 보드 가장자리의 핀 번호)
# GP2~7 손목 모터, GP14~15 EMS 자리는 비워 둔다.

# ---------- 숙련자 Pico (송신, 센서) ----------
EMG1 = 26            # ADC0, 아래팔 굽힘근
EMG2 = 27            # ADC1, 아래팔 폄근

SPI_ID = 0           # MCP3008 두 개가 같은 SPI를 나눠 씀
SCK = 18
MOSI = 19
MISO = 16
CS_BAND = 17         # MCP3008 #1: 팔 밴드 FSR 8개 (CH0~7)
CS_HAND = 22         # MCP3008 #2: 손 FSR 6개 (CH0~5 = 엄지, 검지, 중지, 약지, 소지, 손바닥)

FSR_PINCH = 28       # ADC2 (34번). MCP3008 오기 전 임시: 엄지 끝 FSR 1개 직접 연결
                     #   3V3(36) ─ FSR ─ GP28 ─ 10kΩ ─ GND(33)

I2C_ID = 0           # IMU (MPU-6050 계열): VCC→3V3(36), GND→GND(38)
SDA = 20             # (26)
SCL = 21             # (27)
IMU_ADDR = 0x68

# ---------- 보조자 Pico (수신, 원형 화면 GC9A01) ----------
# 화면 VCC→3V3(36), GND→GND(38)
LCD_SPI_ID = 1
LCD_SCK = 10         # 화면 SCL (14)
LCD_MOSI = 11        # 화면 SDA (15)
LCD_DC = 8           # (11)
LCD_CS = 9           # (12)
LCD_RST = 12         # (16)
LCD_BL = 13          # 백라이트 (17). 화면에 BL 핀이 없으면 안 꽂아도 됨
