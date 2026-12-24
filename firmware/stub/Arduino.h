// Thu vien gia, CHI de kiem cu phap cac file .ino bang g++ (khong thay cho viec bien dich bang Arduino IDE).
#pragma once
#include <initializer_list>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#define IRAM_ATTR
#define constrain(x, a, b) ((x) < (a) ? (a) : (x) > (b) ? (b) : (x))
enum { LOW, HIGH, OUTPUT, INPUT_PULLUP, RISING, WIFI_STA, WL_CONNECTED };
void pinMode(int, int); void digitalWrite(int, int); int digitalRead(int); int analogRead(int); void analogWrite(int, int); void delay(int); void enableLoopWDT();
int digitalPinToInterrupt(int); void attachInterrupt(int, void (*)(), int); uint32_t esp_random(); int64_t esp_timer_get_time();
struct SerialT { void begin(int); void printf(const char *, ...); }; extern SerialT Serial;
struct IPAddress { bool fromString(const char *); };
struct WiFiT { int status(); void mode(int); void setSleep(bool); void begin(const char *, const char *); }; extern WiFiT WiFi;
struct WiFiUDP { void begin(int); void beginPacket(IPAddress, int); size_t write(const uint8_t *, size_t); int endPacket(); int parsePacket(); int read(uint8_t *, size_t); };
struct Preferences { bool begin(const char *); uint32_t getUInt(const char *, uint32_t); size_t putUInt(const char *, uint32_t); void end(); };
