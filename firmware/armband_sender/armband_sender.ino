/*
 * Synchronizing Hands — ESP32 WROOM-32 암밴드 실시간 송신기 ('E2' 154B, 50 Hz, UDP 6100)
 *
 * 센서 구성 (perfboard.png 22×26 퍼프보드 · LOLIN32 Lite · ADC1 6채널 + I2C0):
 *   - EMG1 (굽힘근, 1 kHz)   : GPIO 39 (VN / ADC1_CH3)
 *   - EMG2 (폄근,  1 kHz)    : GPIO 36 (VP / ADC1_CH0)
 *   - FSR1 (100 Hz)          : GPIO 33 (ADC1_CH5)
 *   - FSR2 (100 Hz)          : GPIO 32 (ADC1_CH4)
 *   - FSR3 (100 Hz)          : GPIO 35 (ADC1_CH7)
 *   - FSR4 (100 Hz)          : GPIO 34 (ADC1_CH6)
 *     FSR 배선: 3V3 ─ FSR ─ 핀 ─ 10kΩ ─ GND (누를수록 값 증가)
 *   - IMU1 (MPU-6050)        : SDA=GPIO 19, SCL=GPIO 23, AD0=GND  -> 0x68
 *   - IMU2 (선택 · MPU-6050) : 같은 I2C 버스, AD0=3.3V -> 0x69 (없으면 0으로 송신)
 *   - LED                    : GPIO 22 (LOLIN32 Lite 내장 LED, LOW=켜짐)
 *   * 주의: ESP32는 Wi-Fi 사용 중 ADC2 핀을 읽을 수 없으므로 반드시 위 ADC1 핀만 사용!
 *
 * Arduino IDE 설정:
 *   보드: "ESP32 Dev Module" (esp32 by Espressif Systems)
 *   추가 외부 라이브러리 불필요 (내장 WiFi / WiFiUdp / Wire 만 사용)
 */

#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <Wire.h>
#include "wifi_config.h"

// ───────── 핀 & 프로토콜 설정 (perfboard.png 퍼프보드 배선 기준) ─────────
static const int PIN_EMG1 = 39;  // GPIO 39 (VN / ADC1_CH3)  보드 P16 -> EMG1 SIG Q18
static const int PIN_EMG2 = 36;  // GPIO 36 (VP / ADC1_CH0)  보드 Q16 -> EMG2 SIG S18
static const int PIN_FSR[4] = {33, 32, 35, 34};  // FSR1=33(I행), FSR2=32(L행), FSR3=35(M행), FSR4=34(O행)
static const int PIN_SDA = 19;   // GPIO 19 (MPU-6050 SDA, O3)
static const int PIN_SCL = 23;   // GPIO 23 (MPU-6050 SCL, N3)
static const int PIN_LED = 22;  // LOLIN32 Lite 내장 LED (LOW=켜짐)

static const uint8_t IMU1_ADDR = 0x68;
static const uint8_t IMU2_ADDR = 0x69;

static const uint16_t FIND_PORT   = 6002;
static const uint16_t SENSOR_PORT = 6100;
static const uint8_t  PROTO_VER   = 1;
static const uint8_t  DEVICE_ID   = 1;

// 'E2' 바이너리 패킷 (정확히 154 바이트, little-endian, 패딩 없음)
#pragma pack(push, 1)
struct SlowFrameE2 {
  uint16_t fsr[4];      // 0..1023 (12-bit ADC >> 2)
  int16_t  imu1_acc[3]; // ±4g (8192 LSB/g)
  int16_t  imu1_gyr[3]; // ±500 dps (65.5 LSB/dps)
  int16_t  imu2_acc[3]; // ±4g (8192 LSB/g)
  int16_t  imu2_gyr[3]; // ±500 dps (65.5 LSB/dps)
};

struct PacketE2 {
  char        magic[2];   // 'E', '2'
  uint8_t     ver;
  uint8_t     dev;
  uint16_t    seq;
  uint32_t    t_ms;
  uint16_t    emg[40];    // interleaved: emg1[0], emg2[0], ..., emg1[19], emg2[19] (12-bit 0..4095)
  SlowFrameE2 slow[2];    // 2 frames @ 100 Hz (50 Hz packet)
};
#pragma pack(pop)

static_assert(sizeof(PacketE2) == 154, "PacketE2 must be exactly 154 bytes");

// 더블 버퍼 (Core 0 샘플러 -> Core 1 Wi-Fi 송신)
static PacketE2 pktBuf[2];
static volatile int readyIdx = -1;
static volatile uint32_t overruns = 0;
static volatile uint32_t lateSlots = 0;

static bool imu1Ok = false;
static bool imu2Ok = false;
static uint8_t imu1FailStreak = 0;
static uint8_t imu1ZeroStreak = 0;
static uint32_t imu1NextRetryMs = 0;

static WiFiUDP udp;
static IPAddress pcIp;
static bool pcFound = false;
static bool usbMode = false;  // Wi-Fi 실패 시 USB 시리얼로 전송 (PC: main/usb_bridge.py)

// ───────── MPU-6050 초기화 & 고속 읽기 ─────────
static bool initMpu(uint8_t addr) {
  Wire.beginTransmission(addr);
  if (Wire.endTransmission() != 0) return false;
  auto writeReg = [addr](uint8_t reg, uint8_t val) {
    Wire.beginTransmission(addr);
    Wire.write(reg);
    Wire.write(val);
    Wire.endTransmission();
  };
  writeReg(0x6B, 0x00); // 잠 깨우기
  delay(20);
  writeReg(0x1B, 0x08); // 자이로 ±500 deg/s
  writeReg(0x1C, 0x08); // 가속도 ±4 g
  writeReg(0x1A, 0x03); // 내부 저역 필터 ~44 Hz
  return true;
}

static bool readMpu(uint8_t addr, int16_t acc[3], int16_t gyr[3]) {
  Wire.beginTransmission(addr);
  Wire.write(0x3B);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom((int)addr, 14, (int)true) != 14) return false;
  uint8_t b[14];
  for (int i = 0; i < 14; i++) b[i] = Wire.read();
  acc[0] = (int16_t)((b[0] << 8) | b[1]);
  acc[1] = (int16_t)((b[2] << 8) | b[3]);
  acc[2] = (int16_t)((b[4] << 8) | b[5]);
  // b[6..7] = temperature (skip)
  gyr[0] = (int16_t)((b[8] << 8) | b[9]);
  gyr[1] = (int16_t)((b[10] << 8) | b[11]);
  gyr[2] = (int16_t)((b[12] << 8) | b[13]);
  return true;
}

// ───────── Core 0: 정밀 1 kHz 샘플링 태스크 ─────────
static void samplerTask(void* param) {
  int w = 0;
  uint16_t seq = 0;
  int sampleIdx = 0;
  uint32_t nextUs = micros() + 1000;

  while (true) {
    int32_t waitUs = (int32_t)(nextUs - micros());
    if (waitUs > 1000) {
      vTaskDelay(1);
    }
    while ((int32_t)(nextUs - micros()) > 0) {
      // busy-wait sub-ms precision
    }
    int32_t late = (int32_t)(micros() - nextUs);
    if (late > 400) lateSlots++;
    nextUs = (late > 5000) ? (micros() + 1000) : (nextUs + 1000);

    PacketE2& p = pktBuf[w];
    p.emg[2 * sampleIdx]     = (uint16_t)analogRead(PIN_EMG1);
    p.emg[2 * sampleIdx + 1] = (uint16_t)analogRead(PIN_EMG2);

    // 10 ms마다(100 Hz) FSR 4ch + IMU 2개 순차 분산 읽기 (LoLin32 표준 풀다운 분압: 누를수록 증가)
    int j = sampleIdx % 10;
    SlowFrameE2& sf = p.slow[sampleIdx / 10];
    if (j == 0) {
      sf.fsr[0] = (uint16_t)(analogRead(PIN_FSR[0]) >> 2); // 0..1023
      sf.fsr[1] = (uint16_t)(analogRead(PIN_FSR[1]) >> 2);
    } else if (j == 1) {
      sf.fsr[2] = (uint16_t)(analogRead(PIN_FSR[2]) >> 2);
      sf.fsr[3] = (uint16_t)(analogRead(PIN_FSR[3]) >> 2);
    } else if (j == 2) {
      if (imu1Ok) {
        if (!readMpu(IMU1_ADDR, sf.imu1_acc, sf.imu1_gyr)) {
          memset(sf.imu1_acc, 0, sizeof(sf.imu1_acc));
          memset(sf.imu1_gyr, 0, sizeof(sf.imu1_gyr));
          if (++imu1FailStreak >= 5) {
            imu1Ok = false;
            imu1FailStreak = 0;
            imu1NextRetryMs = millis() + 1000;
          }
        } else {
          imu1FailStreak = 0;
          // MPU-6050 전원 순간 끊김으로 SLEEP 복귀 시 모든 값이 0으로 고정됨 -> 자동 깨우기!
          bool allZero = (sf.imu1_acc[0] == 0 && sf.imu1_acc[1] == 0 && sf.imu1_acc[2] == 0 &&
                          sf.imu1_gyr[0] == 0 && sf.imu1_gyr[1] == 0 && sf.imu1_gyr[2] == 0);
          if (allZero) {
            if (++imu1ZeroStreak >= 20) {
              imu1Ok = false;
              imu1ZeroStreak = 0;
              imu1NextRetryMs = millis() + 500;
            }
          } else {
            imu1ZeroStreak = 0;
          }
        }
      } else {
        memset(sf.imu1_acc, 0, sizeof(sf.imu1_acc));
        memset(sf.imu1_gyr, 0, sizeof(sf.imu1_gyr));
        uint32_t nowMs = millis();
        if ((int32_t)(nowMs - imu1NextRetryMs) >= 0) {
          imu1NextRetryMs = nowMs + 1000;
          // 버스 락업 방지 + 자동 재연결 (전원 켠 채 꽂아도 1초 내 자동 복구!)
          Wire.end();
          Wire.begin(PIN_SDA, PIN_SCL, 100000);
          Wire.setTimeOut(5);
          if (initMpu(IMU1_ADDR)) {
            imu1Ok = true;
            imu1FailStreak = 0;
            imu1ZeroStreak = 0;
          }
        }
      }
    } else if (j == 3) {
      if (imu2Ok) {
        if (!readMpu(IMU2_ADDR, sf.imu2_acc, sf.imu2_gyr)) {
          memset(sf.imu2_acc, 0, sizeof(sf.imu2_acc));
          memset(sf.imu2_gyr, 0, sizeof(sf.imu2_gyr));
        }
      } else {
        memset(sf.imu2_acc, 0, sizeof(sf.imu2_acc));
        memset(sf.imu2_gyr, 0, sizeof(sf.imu2_gyr));
      }
    }

    sampleIdx++;
    if (sampleIdx == 20) {
      p.magic[0] = 'E';
      p.magic[1] = '2';
      p.ver  = PROTO_VER;
      p.dev  = DEVICE_ID;
      p.seq  = seq++;
      p.t_ms = millis();
      if (readyIdx != -1) overruns++;
      readyIdx = w;
      w ^= 1;
      sampleIdx = 0;
      // 20 ms(50 Hz)마다 1 tick 양보해 Core 0 IDLE0 워치독(5초 리부팅) 방지!
      vTaskDelay(1);
    }
  }
}

// ───────── 다중 Wi-Fi 자동 스캔 연결 ─────────
static bool connectWifi() {
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false); // 절전 끄기 (실시간 UDP 지연·손실 방지)
  Serial.println("주변 2.4 GHz Wi-Fi 스캔 중...");
  int n = WiFi.scanNetworks();

  // 스캔에 잡힌 목록 먼저 시도, 그다음 나머지 시도
  bool tried[16] = {false};
  for (int pass = 0; pass < 2; pass++) {
    for (int i = 0; i < WIFI_LIST_COUNT && i < 16; i++) {
      if (tried[i]) continue;
      bool visible = false;
      for (int k = 0; k < n; k++) {
        if (WiFi.SSID(k) == WIFI_LIST[i].ssid) { visible = true; break; }
      }
      if (pass == 0 && !visible) continue;
      tried[i] = true;
      Serial.printf("Wi-Fi 연결 시도: %s\n", WIFI_LIST[i].ssid);
      WiFi.disconnect(true);
      delay(100);
      WiFi.begin(WIFI_LIST[i].ssid, WIFI_LIST[i].pass);
      uint32_t t0 = millis();
      while (WiFi.status() != WL_CONNECTED && millis() - t0 < 10000) {
        digitalWrite(PIN_LED, !digitalRead(PIN_LED));
        delay(200);
      }
      if (WiFi.status() == WL_CONNECTED) {
        Serial.printf("Wi-Fi 연결됨: %s | ESP32 IP: %s\n",
                      WIFI_LIST[i].ssid, WiFi.localIP().toString().c_str());
        return true;
      }
      Serial.printf("  -> 실패: %s\n", WIFI_LIST[i].ssid);
    }
  }
  return false;
}

// ───────── 노트북 허브 자동 탐색 ('SH?' -> 'SH!' UDP 6002) ─────────
static bool findPcHub() {
  IPAddress ip = WiFi.localIP();
  IPAddress mask = WiFi.subnetMask();
  IPAddress bcast(
    ip[0] | (~mask[0] & 0xFF),
    ip[1] | (~mask[1] & 0xFF),
    ip[2] | (~mask[2] & 0xFF),
    ip[3] | (~mask[3] & 0xFF)
  );
  IPAddress fallback;
  bool hasFallback = fallback.fromString(FALLBACK_PC_IP);

  Serial.printf("노트북 허브 찾는 중... (UDP %u 브로드캐스트 %s + 직접 %s)\n",
                FIND_PORT, bcast.toString().c_str(), FALLBACK_PC_IP);

  uint8_t rx[16];
  while (WiFi.status() == WL_CONNECTED) {
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
    udp.beginPacket(bcast, FIND_PORT);
    udp.write((const uint8_t*)"SH?", 3);
    udp.endPacket();
    if (hasFallback) {
      udp.beginPacket(fallback, FIND_PORT);
      udp.write((const uint8_t*)"SH?", 3);
      udp.endPacket();
    }
    uint32_t t0 = millis();
    while (millis() - t0 < 500) {
      int len = udp.parsePacket();
      if (len >= 3) {
        int r = udp.read(rx, sizeof(rx));
        if (r >= 3 && rx[0] == 'S' && rx[1] == 'H' && rx[2] == '!') {
          pcIp = udp.remoteIP();
          Serial.printf("노트북 허브 찾음: %s\n", pcIp.toString().c_str());
          return true;
        }
      }
      delay(10);
    }
  }
  return false;
}

void setup() {
  Serial.setTxBufferSize(2048);
  Serial.begin(115200);
  delay(300);
  pinMode(PIN_LED, OUTPUT);
  digitalWrite(PIN_LED, HIGH);  // 꺼짐 (LOLIN32 Lite 는 LOW=켜짐)

  analogReadResolution(12);       // 0..4095
  analogSetAttenuation(ADC_11db); // 0..3.3V 입력 범위

  Wire.begin(PIN_SDA, PIN_SCL, 100000);
  Wire.setTimeOut(5);
  imu1Ok = initMpu(IMU1_ADDR);
  imu2Ok = false; // IMU2 미사용 (단일 IMU 구성)
  imu1NextRetryMs = millis() + 1000;

  Serial.println("============================================================");
  Serial.println("Synchronizing Hands — ESP32 WROOM-32 암밴드 송신기 ('E2' 154B)");
  Serial.printf("  EMG 2ch : GPIO %d (EMG1), GPIO %d (EMG2) @ 1 kHz\n", PIN_EMG1, PIN_EMG2);
  Serial.printf("  FSR 4ch : GPIO %d, %d, %d, %d @ 100 Hz\n", PIN_FSR[0], PIN_FSR[1], PIN_FSR[2], PIN_FSR[3]);
  Serial.printf("  IMU1 (0x68): %s | IMU2 (0x69): %s\n", imu1Ok ? "OK ✓" : "미연결", imu2Ok ? "OK ✓" : "미연결");
  Serial.println("============================================================");

  if (connectWifi()) {
    udp.begin(0);
    pcFound = findPcHub();
  } else {
    usbMode = true;
    WiFi.mode(WIFI_OFF);
    Serial.println("Wi-Fi 실패 -> USB 시리얼 전송 모드");
  }
  digitalWrite(PIN_LED, LOW);   // 켜짐 = 스트리밍 시작

  // Core 0 에 1 kHz 정밀 샘플링 태스크 고정 배치 (Core 1 은 Wi-Fi UDP 전용)
  xTaskCreatePinnedToCore(samplerTask, "sampler", 4096, nullptr, 2, nullptr, 0);
  Serial.printf("'E2' 50 Hz 스트리밍 시작 -> %s:%u\n", pcIp.toString().c_str(), SENSOR_PORT);
}

void loop() {
  static uint32_t sent = 0, sendErr = 0, lastReport = 0;

  if (usbMode) {
    int u = readyIdx;
    if (u != -1) {
      readyIdx = -1;
      Serial.write((const uint8_t*)&pktBuf[u], sizeof(PacketE2));
    }
    delay(1);
    return;
  }

  if (WiFi.status() != WL_CONNECTED) {
    pcFound = false;
    if (connectWifi()) pcFound = findPcHub();
    return;
  }

  int r = readyIdx;
  if (r != -1 && pcFound) {
    readyIdx = -1;
    udp.beginPacket(pcIp, SENSOR_PORT);
    size_t w = udp.write((const uint8_t*)&pktBuf[r], sizeof(PacketE2));
    bool ok = (udp.endPacket() == 1) && (w == sizeof(PacketE2));
    if (ok) sent++; else sendErr++;
  }

  uint32_t now = millis();
  if (now - lastReport >= 3000) {
    lastReport = now;
    const PacketE2& last = pktBuf[0];
    Serial.printf("송신 %lu pkt (실패 %lu | 덮어씀 %lu | 지연 %lu) | FSR[%u,%u,%u,%u] | IMU1:%s IMU2:%s\n",
                  (unsigned long)sent, (unsigned long)sendErr,
                  (unsigned long)overruns, (unsigned long)lateSlots,
                  last.slow[0].fsr[0], last.slow[0].fsr[1], last.slow[0].fsr[2], last.slow[0].fsr[3],
                  imu1Ok ? "OK" : "OFF", imu2Ok ? "OK" : "OFF");
  }
  delay(1);
}
