// Sua file nay cho dung xe va duong chay cua ban.
#pragma once

#define WIFI_SSID   "ten-wifi-hoac-diem-phat-5G"
#define WIFI_PASS   "mat-khau"
#define EDGE_IP     "192.168.1.10"        // may chay: vericross edge --key-file khoa.txt
#define EDGE_PORT   9700
#define AGV_ID      "A"                   // moi xe mot ma RIENG
#define SHARED_KEY  ""                    // trung voi noi dung khoa.txt (tu 16 ky tu); de trong la khong ky

// Chan noi (ESP32 DevKit, mach cong suat TB6612FNG)
#define PIN_L_PWM 25
#define PIN_L_IN1 26
#define PIN_L_IN2 27
#define PIN_R_PWM 23
#define PIN_R_IN1 18
#define PIN_R_IN2 19
#define PIN_ENC_L 32                      // xung encoder banh trai
#define PIN_ENC_R 33
#define PIN_LINE_L 34                     // cam bien do line trai (analog)
#define PIN_LINE_R 35
#define PIN_MARK  4                       // cam bien thay vach ngang danh dau (LOW khi thay)
#define PIN_CLEAR 0                       // nut BOOT: "da kiem tra, xe nam ngoai giao cat"
#define PIN_LED   2                       // sang khi xe duoc phep o trong giao cat

#define PULSES_PER_M 1200.0               // so xung encoder tren 1 m: day xe dung 1 m roi doc so
#define MARK_BEFORE_LINE 0.80             // vach danh dau nam truoc vach dung bao nhieu met

// Dong hoc: DO TREN XE THAT, dung doan. l_cross = be rong giao cat + chieu dai xe.
static const double V = 0.40, A = 0.50, T_REACT = 0.05, MARGIN = 0.05;
static const double S_REQ = 0.70, L_CROSS = 0.70, LINE0 = 1.50, LAP = 4.00;
static const double RTT_BUDGET = 0.3, RETRY = 0.6, RHO = 0.05;
