# 숙련자 Pico(송신) 핀 배치. 배선이 바뀌면 여기만 고친다.
# GP2~7 손목 모터, GP8~13 화면, GP14~15 EMS 자리는 비워 둔다.

EMG1 = 26            # ADC0, 아래팔 굽힘근
EMG2 = 27            # ADC1, 아래팔 폄근

SPI_ID = 0           # MCP3008 두 개가 같은 SPI를 나눠 씀
SCK = 18
MOSI = 19
MISO = 16
CS_BAND = 17         # MCP3008 #1: 팔 밴드 FSR 8개 (CH0~7)
CS_HAND = 22         # MCP3008 #2: 손 FSR 6개 (CH0~5 = 엄지, 검지, 중지, 약지, 소지, 손바닥)

I2C_ID = 0           # IMU (MPU-6050)
SDA = 20
SCL = 21
IMU_ADDR = 0x68
