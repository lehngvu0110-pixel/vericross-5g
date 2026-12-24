// Xe AGV nho chay giao thuc VeriCross tren ESP32 (Arduino core 2.x tro len).
// Moi quyet dinh di hay dung nam trong vc_agv_step() cua vericross_client.h, dung ma da thu lien thong tren may tinh.
#include <Preferences.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <esp_timer.h>
#include "config.h"
#include "vericross_client.h"

static WiFiUDP udp;
static IPAddress edgeIp;
static vc_agv_t agv;
static volatile uint32_t pulsesL = 0, pulsesR = 0;
static double offset_m = 0, v_meas = 0, v_set = 0, integ = 0;

void IRAM_ATTR onL() { pulsesL++; }
void IRAM_ATTR onR() { pulsesR++; }

static void sendPacket(void *, const uint8_t *b, size_t n) {
  if (WiFi.status() != WL_CONNECTED) return;          // mat mang: coi nhu mat goi, xe tu dung khi het quyen
  udp.beginPacket(edgeIp, EDGE_PORT); udp.write(b, n); udp.endPacket();
}

static void motor(int pwm, int in1, int in2, int duty) {   // duty am: ham nguoc
  digitalWrite(in1, duty >= 0); digitalWrite(in2, duty < 0);
  analogWrite(pwm, constrain(abs(duty), 0, 255));
}

static double travelled() { return (pulsesL + pulsesR) * 0.5 / PULSES_PER_M + offset_m; }

void setup() {
  Serial.begin(115200);
  for (int p : {PIN_L_PWM, PIN_L_IN1, PIN_L_IN2, PIN_R_PWM, PIN_R_IN1, PIN_R_IN2, PIN_LED}) pinMode(p, OUTPUT);
  motor(PIN_L_PWM, PIN_L_IN1, PIN_L_IN2, 0); motor(PIN_R_PWM, PIN_R_IN1, PIN_R_IN2, 0);
  pinMode(PIN_MARK, INPUT_PULLUP); pinMode(PIN_CLEAR, INPUT_PULLUP);
  pinMode(PIN_ENC_L, INPUT_PULLUP); pinMode(PIN_ENC_R, INPUT_PULLUP);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_L), onL, RISING);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_R), onR, RISING);

  // So lan khoi dong luu trong flash: so thu tu yeu cau luon tang, ke ca sau khi mat dien.
  Preferences nv; nv.begin("vericross"); uint32_t boots = nv.getUInt("boots", 0) + 1; nv.putUInt("boots", boots); nv.end();

  WiFi.mode(WIFI_STA); WiFi.setSleep(false); WiFi.begin(WIFI_SSID, WIFI_PASS);
  edgeIp.fromString(EDGE_IP); udp.begin(9701);

  static const vc_cfg_t cfg = {V, A, T_REACT, MARGIN, S_REQ, L_CROSS, LINE0, LAP, RTT_BUDGET, RETRY, RHO};
  vc_agv_init(&agv, &cfg, AGV_ID, ((uint64_t)(esp_random() & 0xFFFF) << 32) | esp_random(), (uint64_t)boots << 20);
  if (strlen(SHARED_KEY) >= 16) { agv.key = (const uint8_t *)SHARED_KEY; agv.klen = strlen(SHARED_KEY); }
  agv.send = sendPacket;
}

void loop() {
  static int64_t last = esp_timer_get_time(), print_at = 0;
  static double last_pos = 0; static bool mark = false, btn = false;
  int64_t now = esp_timer_get_time();
  if (now - last < 5000) return;                      // 200 lan moi giay
  double dt = (now - last) * 1e-6; last = now;

  uint8_t buf[320];
  while (udp.parsePacket() > 0) { int n = udp.read(buf, sizeof buf); if (n > 0) vc_agv_receive(&agv, buf, (size_t)n, esp_timer_get_time()); }

  // Vach danh dau truoc giao cat: xoa sai so tich luy cua encoder. Chi nhan khi lech it va xe con o ngoai.
  bool m = digitalRead(PIN_MARK) == LOW;
  if (m && !mark && agv.state == VC_RUN) {
    double want = LINE0 + agv.laps * LAP - MARK_BEFORE_LINE, err = want - travelled();
    if (fabs(err) < 0.25) { offset_m += err; last_pos += err; }
  }
  mark = m;
  bool b = digitalRead(PIN_CLEAR) == LOW;
  if (b && !btn) vc_clear(&agv);                      // nguoi dung canh xe xac nhan xe o ngoai giao cat
  btn = b;

  double pos = travelled();
  v_meas += 0.2 * ((pos - last_pos) / dt - v_meas); last_pos = pos;
  double cmd = vc_agv_step(&agv, now, pos, v_meas);

  v_set += constrain(cmd - v_set, -A * dt, A * dt);   // doc toc do theo gia toc da khai bao
  double e = v_set - v_meas;
  integ = v_set < 0.02 ? 0 : constrain(integ + e * dt, -0.3, 0.3);
  int duty = v_set < 0.02 ? 0 : (int)(255 * (0.9 * v_set / V * 0.6 + 1.5 * e + 2.0 * integ));
  int steer = (analogRead(PIN_LINE_L) - analogRead(PIN_LINE_R)) / 40;
  motor(PIN_L_PWM, PIN_L_IN1, PIN_L_IN2, duty ? duty - steer : 0);
  motor(PIN_R_PWM, PIN_R_IN1, PIN_R_IN2, duty ? duty + steer : 0);
  digitalWrite(PIN_LED, agv.state == VC_CROSS);

  if (now > print_at) {
    print_at = now + 500000;
    Serial.printf("pos %.2f v %.2f state %d laps %u stops %u overruns %u hold %d wifi %d\n",
                  pos, v_meas, agv.state, (unsigned)agv.laps, (unsigned)agv.stops, (unsigned)agv.overruns, agv.hold, WiFi.status());
  }
}
