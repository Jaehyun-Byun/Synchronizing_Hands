/*
 * Synchronizing Hands — ESP32 WROOM-32 배선 단독 점검 (USB 시리얼 모니터 115200 baud, Wi-Fi 불필요)
 * EMG 2ch + FSR 4ch + IMU 2ch(0x68, 0x69) 가 정상적으로 읽히는지 먼저 확인합니다.
 */

#include <Arduino.h>
#include <Wire.h>

static const int PIN_EMG1 = 39;  // GPIO 39 (VN / ADC1_CH3)  보드 P16 -> EMG1 SIG Q18
static const int PIN_EMG2 = 36;  // GPIO 36 (VP / ADC1_CH0)  보드 Q16 -> EMG2 SIG S18
static const int PIN_FSR[4] = {33, 32, 35, 34};  // FSR1=33(I행), FSR2=32(L행), FSR3=35(M행), FSR4=34(O행)
static const int PIN_SDA = 19;   // GPIO 19 (MPU-6050 SDA, O3)
static const int PIN_SCL = 23;   // GPIO 23 (MPU-6050 SCL, N3)

static bool imu1Ok = false, imu2Ok = false;

static bool initMpu(uint8_t addr) {
  Wire.beginTransmission(addr);
  if (Wire.endTransmission() != 0) return false;
  auto wr = [addr](uint8_t r, uint8_t v) {
    Wire.beginTransmission(addr); Wire.write(r); Wire.write(v); Wire.endTransmission();
  };
  wr(0x6B, 0x00); delay(20);
  wr(0x1B, 0x08); wr(0x1C, 0x08); wr(0x1A, 0x03);
  return true;
}

static bool readMpu(uint8_t addr, float acc[3], float gyr[3]) {
  Wire.beginTransmission(addr); Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)addr, 14, (int)true) != 14) return false;
  uint8_t b[14];
  for (int i = 0; i < 14; i++) b[i] = Wire.read();
  auto s16 = [&](int i) { return (int16_t)((b[i] << 8) | b[i + 1]); };
  acc[0] = s16(0) / 8192.0f; acc[1] = s16(2) / 8192.0f; acc[2] = s16(4) / 8192.0f;
  gyr[0] = s16(8) / 65.5f;   gyr[1] = s16(10) / 65.5f;  gyr[2] = s16(12) / 65.5f;
  return true;
}

void setup() {
  Serial.begin(115200);
  delay(400);
  analogReadResolution(12);
  analogSetAttenuation(ADC_11db);
  Wire.begin(PIN_SDA, PIN_SCL, 400000);

  imu1Ok = initMpu(0x68);
  imu2Ok = initMpu(0x69);

  Serial.println("===================================================================");
  Serial.println("[ESP32 WROOM-32 배선 점검] EMG 2ch + FSR 4ch + IMU 2ch");
  Serial.printf("  I2C (SDA=25, SCL=26) -> IMU1(0x68): %s | IMU2(0x69): %s\n",
                imu1Ok ? "OK ✓" : "미연결", imu2Ok ? "OK ✓" : "미연결");
  Serial.println("===================================================================");
}

void loop() {
  int e1Min = 4095, e1Max = 0, e2Min = 4095, e2Max = 0;
  for (int i = 0; i < 20; i++) {
    int v1 = analogRead(PIN_EMG1), v2 = analogRead(PIN_EMG2);
    if (v1 < e1Min) e1Min = v1; if (v1 > e1Max) e1Max = v1;
    if (v2 < e2Min) e2Min = v2; if (v2 > e2Max) e2Max = v2;
    delayMicroseconds(500);
  }
  int fsr[4];
  for (int k = 0; k < 4; k++) fsr[k] = analogRead(PIN_FSR[k]) >> 2; // LoLin32 표준 풀다운 분압 (누를수록 증가)

  Serial.printf("EMGpp[%4d,%4d] | FSR[%4d,%4d,%4d,%4d]",
                e1Max - e1Min, e2Max - e2Min, fsr[0], fsr[1], fsr[2], fsr[3]);
  float a[3], g[3];
  if (imu1Ok && readMpu(0x68, a, g)) {
    Serial.printf(" | IMU1 G(%+5.1f,%+5.1f,%+5.1f)", g[0], g[1], g[2]);
  } else {
    Serial.print(" | IMU1 OFF");
  }
  if (imu2Ok && readMpu(0x69, a, g)) {
    Serial.printf(" | IMU2 G(%+5.1f,%+5.1f,%+5.1f)", g[0], g[1], g[2]);
  } else {
    Serial.print(" | IMU2 OFF");
  }
  Serial.println();
  delay(200);
}
