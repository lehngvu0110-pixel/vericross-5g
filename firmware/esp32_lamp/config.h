// Sua file nay cho dung den va mang cua ban.
#pragma once

#define WIFI_SSID   "ten-wifi-hoac-diem-phat-5G"
#define WIFI_PASS   "mat-khau"
#define EDGE_IP     "192.168.1.10"        // may chay: vericross edge --lamp
#define EDGE_PORT   9700
#define LAMP_ID     "L1"                  // moi den mot ma rieng
#define SHARED_KEY  ""                    // trung voi noi dung khoa.txt (tu 16 ky tu); de trong la khong ky

#define PIN_GREEN   25                    // ro-le den xanh (thuong mo)
#define PIN_RED_OFF 26                    // ro-le den do: noi qua tiep diem THUONG DONG, mat dien thi den do van sang
#define PIN_CALL    0                     // nut xin qua (nut BOOT)

// Tu luc xe nang qua vach toi luc duoi xe ra khoi giao cat, cong 0,5 s: DO THAT, dung doan.
static const double CLEAR_S = 3.5, RHO = 0.05;
