// Den giao cat cho xe nang chay tren ESP32 (Arduino core 2.x tro len). Mac dinh do; chi xanh khi con loi hua cua may chu.
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_timer.h>
#include <esp_task_wdt.h>
#include "config.h"
#include "vericross_client.h"

static WiFiUDP udp;
static IPAddress edgeIp;
static vc_lamp_t lamp;

static void sendPacket(void *, const uint8_t *b, size_t n) {
  if (WiFi.status() != WL_CONNECTED) return;          // mat mang: khong co loi hua moi, den tu ve do
  udp.beginPacket(edgeIp, EDGE_PORT); udp.write(b, n); udp.endPacket();
}

void setup() {
  pinMode(PIN_GREEN, OUTPUT); pinMode(PIN_RED_OFF, OUTPUT); pinMode(PIN_CALL, INPUT_PULLUP);
  digitalWrite(PIN_GREEN, LOW); digitalWrite(PIN_RED_OFF, LOW);
  Preferences nv; nv.begin("vericross"); uint32_t boots = nv.getUInt("boots", 0) + 1; nv.putUInt("boots", boots); nv.end();
  WiFi.mode(WIFI_STA); WiFi.setSleep(false); WiFi.begin(WIFI_SSID, WIFI_PASS);
  edgeIp.fromString(EDGE_IP); udp.begin(9702);
  vc_lamp_init(&lamp, LAMP_ID, CLEAR_S, RHO, (uint64_t)boots << 32);
  if (strlen(SHARED_KEY) >= 16) { lamp.key = (const uint8_t *)SHARED_KEY; lamp.klen = strlen(SHARED_KEY); }
  lamp.send = sendPacket;
  enableLoopWDT();                                    // chuong trinh treo thi mach tu khoi dong lai, ro-le nha, den ve do
}

void loop() {
  static int64_t call_until = 0;
  int64_t now = esp_timer_get_time();
  uint8_t buf[320];
  while (udp.parsePacket() > 0) { int n = udp.read(buf, sizeof buf); if (n > 0) vc_lamp_receive(&lamp, buf, (size_t)n, esp_timer_get_time()); }
  if (digitalRead(PIN_CALL) == LOW) call_until = now + 15000000;    // bam mot lan: xin qua trong 15 giay
  vc_lamp_state_t s = vc_lamp_step(&lamp, now, now < call_until);
  digitalWrite(PIN_GREEN, s == VC_LAMP_GO);
  digitalWrite(PIN_RED_OFF, s == VC_LAMP_GO || (s == VC_LAMP_LOST && (now / 400000) % 2));   // mat lien lac: do nhap nhay
  delay(5);
}
