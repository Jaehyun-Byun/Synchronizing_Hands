/*
 * Synchronizing Hands — LoLin32 Lite IMU(MPU-6050) 단독 테스트
 * 배선: VCC -> 3.3V, GND -> G, SCL -> 26, SDA -> 25 (추가 라이브러리 불필요)
 */

#include <Arduino.h>
#include <Wire.h>
#include <math.h>

static const int PIN_SDA = 25;
static const int PIN_SCL = 26;
static uint8_t imuAddr = 0;

static bool initMpu(uint8_t addr) {
  Wire.beginTransmission(addr);
  if (Wire.endTransmission() != 0) return false;
  auto wr = [addr](uint8_t reg, uint8_t val) {
    Wire.beginTransmission(addr);
    Wire.write(reg);
    Wire.write(val);
    Wire.endTransmission();
  };
  wr(0x6B, 0x00);  // Sleep 해제
  delay(50);
  wr(0x1B, 0x08);  // Gyro ±500 dps (65.5 LSB/dps)
  wr(0x1C, 0x08);  // Accel ±4g (8192 LSB/g)
  wr(0x1A, 0x03);  // DLPF 44 Hz
  return true;
}

static uint8_t scanI2C() {
  Serial.println("\n[I2C 스캔 중] SDA=GPIO25, SCL=GPIO26 ...");
  uint8_t found = 0;
  for (uint8_t addr = 1; addr < 127; addr++) {
    Wire.beginTransmission(addr);
    if (Wire.endTransmission() == 0) {
      Serial.printf("  -> 장치 발견! 주소: 0x%02X\n", addr);
      if (addr == 0x68 || addr == 0x69) found = addr;
    }
  }
  if (found == 0) {
    Serial.println("  [X] MPU-6050(0x68/0x69) 미발견!");
    Serial.println("      체크: 1) VCC->3.3V, GND->G  2) SCL=26, SDA=25 안 바뀌었는지 확인");
  }
  return found;
}

void setup() {
  Serial.begin(115200);
  delay(600);
  Wire.begin(PIN_SDA, PIN_SCL, 100000);  // 안정성 위해 100kHz로 시작
  Serial.println("==========================================");
  Serial.println("  LoLin32 Lite — MPU-6050 IMU 단독 테스트");
  Serial.println("==========================================");
  imuAddr = scanI2C();
  if (imuAddr != 0) {
    initMpu(imuAddr);
    Serial.printf("  [OK] MPU-6050 (0x%02X) 초기화 완료! 센서를 흔들어보세요.\n\n", imuAddr);
  }
}

void loop() {
  if (imuAddr == 0) {
    delay(2000);
    imuAddr = scanI2C();
    if (imuAddr != 0) initMpu(imuAddr);
    return;
  }

  Wire.beginTransmission(imuAddr);
  Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0 || Wire.requestFrom((int)imuAddr, 14, (int)true) != 14) {
    Serial.println("[경고] IMU 읽기 실패 — 배선 접촉 확인!");
    delay(500);
    return;
  }

  uint8_t b[14];
  for (int i = 0; i < 14; i++) b[i] = Wire.read();
  auto s16 = [&](int i) { return (int16_t)((b[i] << 8) | b[i + 1]); };

  float ax = s16(0) / 8192.0f, ay = s16(2) / 8192.0f, az = s16(4) / 8192.0f;
  float gx = s16(8) / 65.5f,   gy = s16(10) / 65.5f,  gz = s16(12) / 65.5f;
  float roll  = atan2f(ay, az) * 57.2958f;
  float pitch = atan2f(-ax, sqrtf(ay * ay + az * az)) * 57.2958f;

  Serial.printf("Roll:%+6.1f° Pitch:%+6.1f° | Gyro(%+6.1f,%+6.1f,%+6.1f)°/s | Acc(%+.2f,%+.2f,%+.2f)g\n",
                roll, pitch, gx, gy, gz, ax, ay, az);
  delay(200);
}
