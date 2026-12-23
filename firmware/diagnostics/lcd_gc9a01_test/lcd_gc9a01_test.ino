/*
 * Synchronizing Hands — GC9A01 1.28" 원형 시계 LCD 단독 테스트 코드 (WEMOS LoLin32 Lite)
 *
 * ★ 추가 라이브러리 설치 불필요! (ESP32 내장 SPI.h만 사용 → 복붙 후 바로 업로드)
 *
 * 브레드보드 / 퍼프보드 1:1 일직선 순차 배선 (선 꼬임 0개!):
 *   1. RST -> GPIO 5
 *   2. CS  -> GPIO 18
 *   3. DC  -> GPIO 23
 *   4. SDA -> GPIO 19
 *   5. SCL -> GPIO 22
 *   6. GND -> G  (-GND)
 *   7. VCC -> 3V (+3.3V)
 *
 * 동작: 1.5초마다 원형 시계 화면이 [초록 링 → 파랑 링 → 주황 링 → 보라 링] 으로 바뀌며
 *       배선 정상 여부를 즉시 확인할 수 있습니다.
 */

#include <Arduino.h>
#include <SPI.h>

static const int PIN_RST = 5;
static const int PIN_CS  = 18;
static const int PIN_DC  = 23;
static const int PIN_SDA = 19;
static const int PIN_SCL = 22;

static const int LCD_W = 240;
static const int LCD_H = 240;

// RGB888 -> RGB565 (big-endian for GC9A01 SPI)
static inline uint16_t rgb565(uint8_t r, uint8_t g, uint8_t b) {
  return ((uint16_t)(r & 0xF8) << 8) | ((uint16_t)(g & 0xFC) << 3) | (b >> 3);
}

static void lcdCmd(uint8_t c) {
  digitalWrite(PIN_DC, LOW);
  digitalWrite(PIN_CS, LOW);
  SPI.transfer(c);
  digitalWrite(PIN_CS, HIGH);
}

static void lcdData(uint8_t d) {
  digitalWrite(PIN_DC, HIGH);
  digitalWrite(PIN_CS, LOW);
  SPI.transfer(d);
  digitalWrite(PIN_CS, HIGH);
}

static void lcdCmdData(uint8_t c, const uint8_t* data, size_t len) {
  lcdCmd(c);
  if (len > 0) {
    digitalWrite(PIN_DC, HIGH);
    digitalWrite(PIN_CS, LOW);
    for (size_t i = 0; i < len; i++) SPI.transfer(data[i]);
    digitalWrite(PIN_CS, HIGH);
  }
}

static void gc9a01Init() {
  pinMode(PIN_DC, OUTPUT);
  pinMode(PIN_CS, OUTPUT);
  pinMode(PIN_RST, OUTPUT);
  digitalWrite(PIN_CS, HIGH);
  digitalWrite(PIN_DC, HIGH);

  // 하드웨어 리셋
  digitalWrite(PIN_RST, HIGH); delay(20);
  digitalWrite(PIN_RST, LOW);  delay(30);
  digitalWrite(PIN_RST, HIGH); delay(120);

  SPI.beginTransaction(SPISettings(16000000, MSBFIRST, SPI_MODE0));

  lcdCmd(0xEF);
  { uint8_t d[] = {0x14}; lcdCmdData(0xEB, d, sizeof(d)); }
  lcdCmd(0xFE);
  lcdCmd(0xEF);
  { uint8_t d[] = {0x14}; lcdCmdData(0xEB, d, sizeof(d)); }
  { uint8_t d[] = {0x40}; lcdCmdData(0x84, d, sizeof(d)); }
  { uint8_t d[] = {0xFF}; lcdCmdData(0x85, d, sizeof(d)); }
  { uint8_t d[] = {0xFF}; lcdCmdData(0x86, d, sizeof(d)); }
  { uint8_t d[] = {0xFF}; lcdCmdData(0x87, d, sizeof(d)); }
  { uint8_t d[] = {0x0A}; lcdCmdData(0x88, d, sizeof(d)); }
  { uint8_t d[] = {0x21}; lcdCmdData(0x89, d, sizeof(d)); }
  { uint8_t d[] = {0x00}; lcdCmdData(0x8A, d, sizeof(d)); }
  { uint8_t d[] = {0x80}; lcdCmdData(0x8B, d, sizeof(d)); }
  { uint8_t d[] = {0x01}; lcdCmdData(0x8C, d, sizeof(d)); }
  { uint8_t d[] = {0x01}; lcdCmdData(0x8D, d, sizeof(d)); }
  { uint8_t d[] = {0xFF}; lcdCmdData(0x8E, d, sizeof(d)); }
  { uint8_t d[] = {0xFF}; lcdCmdData(0x8F, d, sizeof(d)); }
  { uint8_t d[] = {0x00, 0x20}; lcdCmdData(0xB6, d, sizeof(d)); }
  { uint8_t d[] = {0x08}; lcdCmdData(0x36, d, sizeof(d)); } // MADCTL (BGR)
  { uint8_t d[] = {0x05}; lcdCmdData(0x3A, d, sizeof(d)); } // 16-bit RGB565
  { uint8_t d[] = {0x08, 0x08, 0x08, 0x08}; lcdCmdData(0x90, d, sizeof(d)); }
  { uint8_t d[] = {0x06}; lcdCmdData(0xBD, d, sizeof(d)); }
  { uint8_t d[] = {0x00}; lcdCmdData(0xBC, d, sizeof(d)); }
  { uint8_t d[] = {0x60, 0x01, 0x04}; lcdCmdData(0xFF, d, sizeof(d)); }
  { uint8_t d[] = {0x13}; lcdCmdData(0xC3, d, sizeof(d)); }
  { uint8_t d[] = {0x13}; lcdCmdData(0xC4, d, sizeof(d)); }
  { uint8_t d[] = {0x22}; lcdCmdData(0xC9, d, sizeof(d)); }
  { uint8_t d[] = {0x11}; lcdCmdData(0xBE, d, sizeof(d)); }
  { uint8_t d[] = {0x10, 0x0E}; lcdCmdData(0xE1, d, sizeof(d)); }
  { uint8_t d[] = {0x21, 0x0C, 0x02}; lcdCmdData(0xDF, d, sizeof(d)); }
  { uint8_t d[] = {0x45, 0x09, 0x08, 0x08, 0x26, 0x2A}; lcdCmdData(0xF0, d, sizeof(d)); }
  { uint8_t d[] = {0x43, 0x70, 0x72, 0x36, 0x37, 0x6F}; lcdCmdData(0xF1, d, sizeof(d)); }
  { uint8_t d[] = {0x45, 0x09, 0x08, 0x08, 0x26, 0x2A}; lcdCmdData(0xF2, d, sizeof(d)); }
  { uint8_t d[] = {0x43, 0x70, 0x72, 0x36, 0x37, 0x6F}; lcdCmdData(0xF3, d, sizeof(d)); }
  { uint8_t d[] = {0x1B, 0x0B}; lcdCmdData(0xED, d, sizeof(d)); }
  { uint8_t d[] = {0x77}; lcdCmdData(0xAE, d, sizeof(d)); }
  { uint8_t d[] = {0x63}; lcdCmdData(0xCD, d, sizeof(d)); }
  { uint8_t d[] = {0x07, 0x07, 0x04, 0x0E, 0x0F, 0x09, 0x07, 0x08, 0x03}; lcdCmdData(0x70, d, sizeof(d)); }
  { uint8_t d[] = {0x34}; lcdCmdData(0xE8, d, sizeof(d)); }
  { uint8_t d[] = {0x18, 0x0D, 0x71, 0xED, 0x70, 0x70, 0x18, 0x0F, 0x71, 0xEF, 0x70, 0x70}; lcdCmdData(0x62, d, sizeof(d)); }
  { uint8_t d[] = {0x18, 0x11, 0x71, 0xF1, 0x70, 0x70, 0x18, 0x13, 0x71, 0xF3, 0x70, 0x70}; lcdCmdData(0x63, d, sizeof(d)); }
  { uint8_t d[] = {0x28, 0x29, 0xF1, 0x01, 0xF1, 0x00, 0x07}; lcdCmdData(0x64, d, sizeof(d)); }
  { uint8_t d[] = {0x3C, 0x00, 0xCD, 0x67, 0x45, 0x45, 0x10, 0x00, 0x00, 0x00}; lcdCmdData(0x66, d, sizeof(d)); }
  { uint8_t d[] = {0x00, 0x3C, 0x00, 0x00, 0x00, 0x01, 0x54, 0x10, 0x32, 0x98}; lcdCmdData(0x67, d, sizeof(d)); }
  { uint8_t d[] = {0x10, 0x85, 0x80, 0x00, 0x00, 0x4E, 0x00}; lcdCmdData(0x74, d, sizeof(d)); }
  { uint8_t d[] = {0x3E, 0x07}; lcdCmdData(0x98, d, sizeof(d)); }
  lcdCmd(0x35);
  lcdCmd(0x21); // Display Inversion ON (GC9A01 필수!)

  lcdCmd(0x11); // Sleep Out
  SPI.endTransaction();
  delay(120);

  SPI.beginTransaction(SPISettings(16000000, MSBFIRST, SPI_MODE0));
  lcdCmd(0x29); // Display ON
  SPI.endTransaction();
  delay(20);
}

// 원형 시계 링 + 중앙 코어 화면 그리기 (한 줄씩 고속 스트리밍)
static void drawWatchRing(uint16_t ringCol, uint16_t coreCol, uint16_t bgCol) {
  static uint8_t lineBuf[LCD_W * 2];

  SPI.beginTransaction(SPISettings(16000000, MSBFIRST, SPI_MODE0));
  { uint8_t d[] = {0, 0, 0, LCD_W - 1}; lcdCmdData(0x2A, d, 4); }
  { uint8_t d[] = {0, 0, 0, LCD_H - 1}; lcdCmdData(0x2B, d, 4); }
  lcdCmd(0x2C);

  digitalWrite(PIN_DC, HIGH);
  digitalWrite(PIN_CS, LOW);

  for (int y = 0; y < LCD_H; y++) {
    int dy = y - 120;
    int dy2 = dy * dy;
    for (int x = 0; x < LCD_W; x++) {
      int dx = x - 120;
      int r2 = dx * dx + dy2;
      uint16_t c = bgCol;
      if (r2 >= 96 * 96 && r2 <= 114 * 114) {
        c = ringCol;         // 바깥쪽 밝은 시계 링
      } else if (r2 <= 42 * 42) {
        c = coreCol;         // 중앙 상태 원
      }
      lineBuf[2 * x]     = (uint8_t)(c >> 8);
      lineBuf[2 * x + 1] = (uint8_t)(c & 0xFF);
    }
    SPI.writeBytes(lineBuf, sizeof(lineBuf));
  }

  digitalWrite(PIN_CS, HIGH);
  SPI.endTransaction();
}

void setup() {
  Serial.begin(115200);
  delay(200);
  Serial.println("[GC9A01] 초기화 시작...");
  SPI.begin(PIN_SCL, -1, PIN_SDA, PIN_CS);
  gc9a01Init();
  Serial.println("[GC9A01] 초기화 완료! 원형 컬러 링 테스트 시작");
}

void loop() {
  const uint16_t bg = rgb565(10, 14, 22);
  drawWatchRing(rgb565(16, 185, 129),  rgb565(52, 211, 153),  bg); // 초록 (전부 피기 / 정상)
  delay(1200);
  drawWatchRing(rgb565(37, 125, 224),  rgb565(96, 165, 250),  bg); // 파랑 (손가락 1)
  delay(1200);
  drawWatchRing(rgb565(124, 58, 237),  rgb565(167, 139, 250), bg); // 보라 (드라이버)
  delay(1200);
  drawWatchRing(rgb565(249, 115, 22),  rgb565(251, 146, 60),  bg); // 주황 (누르기)
  delay(1200);
}
