// Jam Ubat button: a demo device for grandparents who can't use a phone.
// The family makes the medicine clock in the Jam Ubat app and sends it here by Bluetooth.
// At each medicine time the box lights up and speaks; grandma presses the button when she has taken it.
// Pressing again for the same time says "already taken, don't take it again" (a missed dose must never become two).
//
// Board: ESP32-S3 DevKitC (N16R8).
// Sound, two choices (USE_DY_SV19T below):
//   1 = DY-SV19T MP3 module (our part): has its own amplifier; the voice clips are on its TF card (audio/sd_card).
//   0 = MAX98357A I2S amplifier: the voice clips are in the ESP32's own flash (clips.h).
// Wiring with the DY-SV19T:
//   GPIO17 (ESP32 TX) - module RX/IO2         GPIO18 (ESP32 RX) - module TX/IO1   (DY-SV19T pin names)
//   5Vin - module 5V_VDD                      G - module GND
//   (our clone board gives 5 V on 5Vin only after its "IN-OUT" pads are bridged; see README)
//   module CON1 - GND, CON2 - GND, CON3 - 220 ohm..1k resistor - 3V3   (= UART mode, 9600 baud; 10k is too weak)
//   speaker - module SPK+ and SPK-
// Common:
//   GPIO4 - button (tactile switch) - GND     GPIO0 (the board's BOOT button) works too
//   GPIO5 - 220 ohm - LED on the lid - GND    the board's own RGB light (GPIO48) shows the same
// Demo without the phone: hold the button for 2 seconds = the next medicine time rings now.
// WiFi (16 Dec, optional): with a hotspot name and password in secrets.h the button takes the time from the internet
// (Malaysia, UTC+8), so it no longer needs a phone to tell it "now"; the phone's time stays the fallback. WiFi never
// holds up the button or the voice: without WiFi everything works as before. From 17 Dec a "taken" press can also
// tell the family through the Jam Ubat API (TAKEN_HOOK_ON in secrets.h, off by default).
// Demo only (organisers' condition, 13 Dec 2026): not a product for sale.

#define USE_DY_SV19T 1

#include <Arduino.h>
#include <WiFi.h>
#include <NetworkClientSecure.h>
#include <HTTPClient.h>
#include "esp_sntp.h"
#include "amazon_root_ca1.h"
// The WiFi name and password, and the taken hook: in secrets.h (git-ignored; made from secrets.example.h).
// Without secrets.h the sketch still builds, with WiFi off.
#if __has_include("secrets.h")
#include "secrets.h"
#else
#include "secrets.example.h"
#endif
#ifndef TAKEN_HOOK_ON
#define TAKEN_HOOK_ON 0
#define TAKEN_URL ""
#define TAKEN_TOKEN ""
#endif
#ifndef TAKEN_TOKEN_HEADER
#define TAKEN_TOKEN_HEADER "x-api-key"
#endif
#if !USE_DY_SV19T
#include <ESP_I2S.h>
#include "clips.h"
#endif
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLE2902.h>
#include <Preferences.h>
#include <ArduinoJson.h>
#include <sys/time.h>
#include <time.h>
#include "driver/gpio.h"


const int PIN_BUTTON = 4;
const int PIN_BOOT = 0;
const int PIN_LED = 5;
#if USE_DY_SV19T
const int PIN_DY_TX = 17;   // to the module's RX/IO2 (DY-SV19T)
const int PIN_DY_RX = 18;   // to the module's TX/IO1 (DY-SV19T)
const int PIN_DY_BUSY = 16; // optional: the module's CON3/BUSY (keep its resistor to 3V3); low while a sound plays
const uint8_t VOLUME = 24;  // 0-30. 30 on 14 Dec (25 a bit quiet), but with WiFi on, 30 sometimes cut sentences off
                            // after 0.5 s (the 5 V sags; fine with the speaker unplugged): 24 on 17 Dec (Alvin)
#else
const int PIN_BCLK = 6;     // MAX98357A BCLK
const int PIN_LRC = 7;      // MAX98357A LRC
const int PIN_DIN = 15;     // MAX98357A DIN
#endif

const char *SERVICE_UUID = "8f3a0001-6a75-4d2a-9b1e-4a616d556274";   // "JamUbt"
const char *CLOCK_UUID = "8f3a0002-6a75-4d2a-9b1e-4a616d556274";     // phone writes the clock (JSON)
const char *LOG_UUID = "8f3a0003-6a75-4d2a-9b1e-4a616d556274";       // phone reads what was taken today (JSON)

const char *SLOT_NAMES[4] = {"morning", "noon", "evening", "bedtime"};
const int BEFORE_MIN = 60;      // a medicine time counts as "now" from 60 min before...
const int AFTER_MIN = 120;      // ...to 120 min after (the same window as the app's "What do I take now?")
const int REPEAT_MIN = 10;      // speak again after 10 minutes if not pressed (the app's calendar does the same)
const int MAX_SPOKEN = 3;
const unsigned long LONG_PRESS_MS = 2000;

// Finale (18 Dec, Alvin): on stage the button speaks English (the Daniel clips, tracks 17-24), whatever language the
// phone sent or the board saved. "" = follow the phone's language again (the family's choice).
const char *STAGE_LANG = "en";
// Finale (18 Dec): the slot the button uses on stage, whatever the time: 0 = morning (the slide quotes "Time for your
// morning medicine."). Holding 2 s rings it, a press with nothing ringing also counts as it (never "not medicine time
// yet" on stage), and the box never rings by itself (so nobody silences an 08:00 ring and uses up the slot before the
// demo). -1 = normal: rings at the clock's times; the slot due now, else the next one.
const int STAGE_SLOT = 0;

const char *TZ_MALAYSIA = "MYT-8";              // UTC+8, no summer time (POSIX writes the sign the other way round)
const long PHONE_SHIFT_S = 8 * 3600;             // the phone sends its wall clock as if it were UTC: shift it to real UTC
const unsigned long WIFI_FIRST_TRY_MS = 20000;   // at power-on: blink while trying, for at most 20 s
const unsigned long WIFI_RETRY_MS = 30000;       // after that: try again every 30 s, quietly, in the background

#if USE_DY_SV19T
HardwareSerial dy(1);
#else
I2SClass i2s;
#endif
Preferences prefs;
BLECharacteristic *logChar = nullptr;

int slotMin[4] = {8 * 60, -1, 19 * 60, -1};   // minutes after midnight; -1 = no medicine at that time
String lang = "zh";
bool timeSet = false;
enum TimeSource { TIME_NONE, TIME_PHONE, TIME_INTERNET };
TimeSource timeSource = TIME_NONE;

// WiFi and internet time.
bool wifiOn = false;                  // secrets.h has a WiFi name
bool wifiWasUp = false;
bool wifiBootBlink = false;           // the first try after power-on (the light blinks)
unsigned long wifiTryMs = 0;
unsigned long ledHoldUntil = 0;       // "connected": the light stays on for 1 s
volatile uint8_t wifiLastReason = 0;  // why the last try failed (shown by the 'n' console command)
bool ntpStarted = false;
volatile bool ntpSynced = false;      // set by the internet time (SNTP) task
volatile unsigned long ntpSyncedMs = 0;

// The taken hook (17 Dec): a "taken" press is queued and sent by its own task, so the button never waits for the network.
struct TakenEvent { int8_t slot; int16_t minute; };   // minute -1 = the time is not known
bool hookOn = false;
QueueHandle_t takenQueue = nullptr;
volatile int hookLastCode = 0;        // 0 = nothing sent yet; else the HTTP status, or a negative HTTPClient error
char hookLastStatus[16] = "";         // the API's answer: sent, already, failed:send, failed:limit
volatile unsigned long hookLastMs = 0;

// Today's state.
int today = -1;              // day of the year, to start a new day at midnight
int takenAt[4] = {-1, -1, -1, -1};
int ringing = -1;            // the slot that is ringing now, or -1
int spoken = 0;
unsigned long lastSpokenMs = 0;
int lastTaken = -1;          // the slot taken last, so a second press still knows it (also before the phone set the time)
unsigned long lastTakenMs = 0;
volatile bool pendingSynced = false;

// ---------- sound and light ----------

const char *LANGS[3] = {"zh", "ms", "en"};
const char *CLIP_NAMES[8] = {"morning", "noon", "evening", "bedtime", "taken", "already", "notyet", "synced"};

#if USE_DY_SV19T
// DY-SV19T frame: AA, command, length, data..., checksum (the low byte of the sum of all bytes before it).
void dySend(uint8_t cmd, const uint8_t *data, uint8_t len) {
  uint8_t sum = 0xAA + cmd + len;
  dy.write(0xAA);
  dy.write(cmd);
  dy.write(len);
  for (uint8_t i = 0; i < len; i++) {
    dy.write(data[i]);
    sum += data[i];
  }
  dy.write(sum);
}
#endif

// The clips are numbered in this order: zh 1-8, ms 9-16, en 17-24 (audio/sd_card/00001.mp3 ...).
void play(const char *name) {
  String voice = STAGE_LANG[0] ? String(STAGE_LANG) : lang;
  int l = (voice == "zh") ? 0 : (voice == "ms") ? 1 : 2;
  for (int c = 0; c < 8; c++) {
    if (strcmp(CLIP_NAMES[c], name) != 0) continue;
    Serial.printf("say %s/%s\n", LANGS[l], name);
#if USE_DY_SV19T
    uint16_t track = l * 8 + c + 1;
    uint8_t data[2] = {(uint8_t)(track >> 8), (uint8_t)(track & 0xFF)};
    dySend(0x07, data, 2);   // play this track number
#else
    for (size_t i = 0; i < CLIP_COUNT; i++) {
      if (strcmp(CLIPS[i].lang, LANGS[l]) == 0 && strcmp(CLIPS[i].name, name) == 0) i2s.playMP3(CLIPS[i].data, CLIPS[i].len);
    }
#endif
    return;
  }
}

void light(uint8_t r, uint8_t g, uint8_t b) {
  digitalWrite(PIN_LED, (r || g || b) ? HIGH : LOW);
#ifdef RGB_BUILTIN
  rgbLedWrite(RGB_BUILTIN, r / 4, g / 4, b / 4);
#endif
}

void flash(uint8_t r, uint8_t g, uint8_t b, int times) {
  for (int i = 0; i < times; i++) {
    light(r, g, b);
    delay(150);
    light(0, 0, 0);
    delay(150);
  }
}

// ---------- time ----------

// The board's clock holds real UTC (from the internet, or the phone's time shifted back 8 h) and shows Malaysian time.
// Before any time is known it counts from 00:00 at power-on, as it always did.
int nowMinutes(struct tm &t) {
  time_t now = time(nullptr);
  if (timeSet) localtime_r(&now, &t);
  else gmtime_r(&now, &t);
  return t.tm_hour * 60 + t.tm_min;
}

void newDayIfNeeded(struct tm &t) {
  if (t.tm_yday != today) {
    today = t.tm_yday;
    for (int i = 0; i < 4; i++) takenAt[i] = -1;
    ringing = -1;
    lastTaken = -1;
  }
}

// The slot whose window holds this minute; the later one when two overlap (like the app).
int slotNow(int minute) {
  int found = -1;
  for (int i = 0; i < 4; i++) {
    if (slotMin[i] < 0) continue;
    if (minute >= slotMin[i] - BEFORE_MIN && minute <= slotMin[i] + AFTER_MIN) found = i;
  }
  return found;
}

int nextSlot(int minute) {
  int best = -1, bestGap = 24 * 60 + 1;
  for (int i = 0; i < 4; i++) {
    if (slotMin[i] < 0) continue;
    int gap = (slotMin[i] - minute + 24 * 60) % (24 * 60);
    if (gap < bestGap) { bestGap = gap; best = i; }
  }
  return best;
}

// ---------- what the phone sees ----------

void publishLog() {
  if (!logChar) return;
  JsonDocument doc;
  doc["timeSet"] = timeSet;
  JsonObject taken = doc["taken"].to<JsonObject>();
  for (int i = 0; i < 4; i++) {
    if (takenAt[i] >= 0) {
      char hhmm[6];
      snprintf(hhmm, sizeof(hhmm), "%02d:%02d", takenAt[i] / 60, takenAt[i] % 60);
      taken[SLOT_NAMES[i]] = hhmm;
    }
  }
  String text;
  serializeJson(doc, text);
  logChar->setValue(text.c_str());
  logChar->notify();
}

void saveClock() {
  prefs.begin("jamubat", false);
  prefs.putBytes("slots", slotMin, sizeof(slotMin));
  prefs.putString("lang", lang);
  prefs.end();
}

void loadClock() {
  prefs.begin("jamubat", true);
  if (prefs.getBytesLength("slots") == sizeof(slotMin)) prefs.getBytes("slots", slotMin, sizeof(slotMin));
  lang = prefs.getString("lang", "zh");
  prefs.end();
}

// {"now": 1765612800, "lang": "zh", "slots": {"morning": "08:00", "noon": null, "evening": "19:00", "bedtime": null}}
// "now" is the phone's local time in seconds since 1970, as if it were UTC.
// Once the internet time has come in, the phone's "now" is not used (the times and language still are).
class ClockWritten : public BLECharacteristicCallbacks {
  void onWrite(BLECharacteristic *c) override {
    JsonDocument doc;
    if (deserializeJson(doc, c->getValue().c_str())) {
      Serial.println("clock: not JSON");
      return;
    }
    if (!doc["now"].isNull()) {
      if (ntpSynced) {
        Serial.println("clock: the phone's time is not needed (internet time is in use)");
      } else {
        struct timeval tv = {(time_t)doc["now"].as<uint32_t>() - PHONE_SHIFT_S, 0};
        settimeofday(&tv, nullptr);
        timeSet = true;
        timeSource = TIME_PHONE;
      }
    }
    if (doc["lang"].is<const char *>()) lang = doc["lang"].as<const char *>();
    JsonObject slots = doc["slots"];
    if (!slots.isNull()) {
      for (int i = 0; i < 4; i++) {
        const char *hhmm = slots[SLOT_NAMES[i]] | "";
        int h, m;
        slotMin[i] = (sscanf(hhmm, "%d:%d", &h, &m) == 2 && h >= 0 && h < 24 && m >= 0 && m < 60) ? h * 60 + m : -1;
      }
    }
    saveClock();
    pendingSynced = true;   // speak in loop(), not inside the Bluetooth callback
    Serial.printf("clock: lang %s, times %d %d %d %d\n", lang.c_str(), slotMin[0], slotMin[1], slotMin[2], slotMin[3]);
  }
};

class Connection : public BLEServerCallbacks {
  void onDisconnect(BLEServer *server) override { server->startAdvertising(); }
};

void startBluetooth() {
  BLEDevice::init("Jam Ubat Button");
  BLEServer *server = BLEDevice::createServer();
  server->setCallbacks(new Connection());
  BLEService *service = server->createService(SERVICE_UUID);
  BLECharacteristic *clockChar = service->createCharacteristic(CLOCK_UUID, BLECharacteristic::PROPERTY_WRITE);
  clockChar->setCallbacks(new ClockWritten());
  logChar = service->createCharacteristic(LOG_UUID, BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
  logChar->addDescriptor(new BLE2902());
  service->start();
  BLEAdvertising *adv = BLEDevice::getAdvertising();
  adv->addServiceUUID(SERVICE_UUID);
  adv->setScanResponse(true);
  BLEDevice::startAdvertising();
}

// ---------- WiFi, internet time, telling the family ----------
// Nothing here waits for the network: the loop only looks at the WiFi state, and the HTTPS call runs in its own task.

void onWifiDisconnected(arduino_event_id_t event, arduino_event_info_t info) {
  uint8_t reason = info.wifi_sta_disconnected.reason;
  // ASSOC_LEAVE and STA_LEAVING come from our own disconnect before a retry: keep the real reason (e.g. NO_AP_FOUND).
  if (reason != WIFI_REASON_ASSOC_LEAVE && reason != WIFI_REASON_STA_LEAVING) wifiLastReason = reason;
}

void onNtpSync(struct timeval *tv) {   // runs in the SNTP task: only set flags here
  ntpSynced = true;
  ntpSyncedMs = millis();
}

void startWifi() {
  wifiOn = strlen(WIFI_SSID) > 0;
  if (!wifiOn) {
    Serial.println("wifi: off (no WiFi name in secrets.h); the button works offline");
    return;
  }
  WiFi.persistent(false);         // keep the password out of the board's saved settings
  WiFi.setHostname("jamubat-button");
  WiFi.mode(WIFI_STA);
  WiFi.setAutoReconnect(false);   // we try again every 30 s ourselves: a missing hotspot must not keep the radio
                                  // scanning, because Bluetooth shares it. WiFi's modem sleep stays on (the default):
                                  // the ESP32 needs it when WiFi and Bluetooth run together.
  WiFi.onEvent(onWifiDisconnected, ARDUINO_EVENT_WIFI_STA_DISCONNECTED);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  WiFi.setTxPower(WIFI_POWER_13dBm);   // less current per WiFi burst (the speaker shares the 5 V); the hotspot is close
  wifiTryMs = millis();
  wifiBootBlink = true;
  Serial.println("wifi: connecting (the light blinks, at most 20 s)");
}

void wifiTick() {
  if (!wifiOn) return;
  unsigned long now = millis();
  bool up = WiFi.status() == WL_CONNECTED;
  if (up && !wifiWasUp) {
    wifiWasUp = true;
    Serial.printf("wifi: connected, IP %s, signal %d dBm\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
    if (!ntpStarted) {   // SNTP then keeps itself up to date (every hour), also after WiFi comes back
      sntp_set_time_sync_notification_cb(onNtpSync);
      configTzTime(TZ_MALAYSIA, "pool.ntp.org", "time.google.com", "time.cloudflare.com");
      ntpStarted = true;
    }
    if (wifiBootBlink) {
      wifiBootBlink = false;
      ledHoldUntil = now + 1000;
      if (ringing < 0) light(0, 80, 255);
    }
  } else if (!up && wifiWasUp) {
    wifiWasUp = false;
    wifiTryMs = now - WIFI_RETRY_MS + 3000;   // try again in 3 s
    Serial.println("wifi: lost; the button works on, trying again in the background");
  }
  if (!up && now - wifiTryMs > (wifiBootBlink ? WIFI_FIRST_TRY_MS : WIFI_RETRY_MS)) {
    if (wifiBootBlink) {
      wifiBootBlink = false;
      if (ringing < 0) light(0, 0, 0);
      Serial.println("wifi: no connection after 20 s; the button works offline and tries again every 30 s ('n' for details)");
    }
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    wifiTryMs = now;
  }
  if (ntpSynced && timeSource != TIME_INTERNET) {
    timeSet = true;
    timeSource = TIME_INTERNET;
    struct tm t;
    nowMinutes(t);
    Serial.printf("time: from the internet, %04d-%02d-%02d %02d:%02d (Malaysia)\n", t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min);
  }
  // The light, only while nothing is ringing: blink during the first try, on for 1 s once connected.
  if (ringing < 0) {
    static int blinkShown = -1;
    if (wifiBootBlink) {
      int on = (now / 250) % 2;
      if (on != blinkShown) light(0, on ? 80 : 0, on ? 255 : 0);
      blinkShown = on;
    } else if (ledHoldUntil && (long)(now - ledHoldUntil) > 0) {
      ledHoldUntil = 0;
      light(0, 0, 0);
    }
  }
}

// The API (POST /prod/family-link/{link id}/taken, x-api-key; branch whatsapp-taken, 16 Dec) takes exactly
// {"slot": "morning", "time": "08:05"} ("time" may be left out: the server then uses its own Malaysian time) and answers
// HTTP 200 with {"status": "sent"}, {"status": "already"} (this time of day was told today: no second WhatsApp),
// {"status": "failed", "reason": "send"} (WhatsApp refused; the server lets a retry send) or "reason": "limit" (today's cap).
// Other answers: 400 the body, 403 the API key, 404 the alert is off, 410 the link ended or was removed, 429 too many, 502.
//
// One HTTPS POST with the slot and the time only. The certificate is checked against Amazon Root CA 1.
// Returns the HTTP status (or a negative HTTPClient error); 'status' gets the API's answer word.
int postTaken(const TakenEvent &ev, String &status) {
  NetworkClientSecure tls;
  tls.setCACert(AMAZON_ROOT_CA1);
  tls.setHandshakeTimeout(15);
  HTTPClient http;
  http.setConnectTimeout(10000);
  http.setTimeout(10000);
  if (!http.begin(tls, TAKEN_URL)) return -100;
  http.addHeader("Content-Type", "application/json");
  if (strlen(TAKEN_TOKEN) > 0) http.addHeader(TAKEN_TOKEN_HEADER, TAKEN_TOKEN);
  char body[48];
  if (ev.minute >= 0) {
    snprintf(body, sizeof(body), "{\"slot\":\"%s\",\"time\":\"%02d:%02d\"}", SLOT_NAMES[ev.slot], ev.minute / 60, ev.minute % 60);
  } else {
    snprintf(body, sizeof(body), "{\"slot\":\"%s\"}", SLOT_NAMES[ev.slot]);
  }
  int code = http.POST((uint8_t *)body, strlen(body));
  status = "";
  if (code > 0) {
    JsonDocument answer;
    if (!deserializeJson(answer, http.getString())) {
      status = answer["status"] | "";
      if (status == "failed") status += String(":") + (answer["reason"] | "?");
    }
  }
  http.end();
  return code;
}

const char *hookMeaning(int code, const char *status) {
  if (code == 200 && strcmp(status, "sent") == 0) return "the family was told";
  if (code == 200 && strcmp(status, "already") == 0) return "already told today, no second WhatsApp";
  if (code == 200 && strcmp(status, "failed:send") == 0) return "WhatsApp refused it; trying again";
  if (code == 200 && strcmp(status, "failed:limit") == 0) return "today's WhatsApp limit reached";
  if (code == 400) return "the API refused the body";
  if (code == 403) return "wrong API key (TAKEN_TOKEN)";
  if (code == 404) return "the WhatsApp alert is off on the server, or the URL is wrong";
  if (code == 410) return "this family link ended or was removed: make a new one";
  if (code == 429) return "too many requests; trying again";
  if (code < 0) return "no connection to the API (network or certificate)";
  return "server error; trying again";
}

// Up to 5 tries over about 2.5 minutes. Sending again is harmless: the API sends at most one WhatsApp per link,
// day and time of day, and answers "already" after that.
void takenWorker(void *) {
  TakenEvent ev;
  for (;;) {
    if (xQueueReceive(takenQueue, &ev, portMAX_DELAY) != pdTRUE) continue;
    for (int attempt = 1; attempt <= 5; attempt++) {
      if (WiFi.status() == WL_CONNECTED) {
        String status;
        int code = postTaken(ev, status);
        strlcpy(hookLastStatus, status.c_str(), sizeof(hookLastStatus));
        hookLastCode = code;
        hookLastMs = millis();
        Serial.printf("family: %s, answer %d %s (%s)\n", SLOT_NAMES[ev.slot], code, status.c_str(), hookMeaning(code, status.c_str()));
        bool done = (code == 200 && (status == "sent" || status == "already" || status == "failed:limit")) ||
                    (code >= 400 && code < 500 && code != 408 && code != 429);   // wrong URL, key or link: retrying won't help
        if (done) break;
      } else {
        Serial.printf("family: no WiFi yet for %s (try %d of 5)\n", SLOT_NAMES[ev.slot], attempt);
      }
      if (attempt < 5) vTaskDelay(pdMS_TO_TICKS(15000UL * attempt));
    }
  }
}

void startTakenHook() {
  hookOn = TAKEN_HOOK_ON && wifiOn && strncmp(TAKEN_URL, "https://", 8) == 0;
  if (TAKEN_HOOK_ON && !hookOn) Serial.println("family: the hook needs WiFi and an https:// URL in secrets.h; it stays off");
  if (!hookOn) return;
  String url = TAKEN_URL;
  if (url.indexOf("/family-link/") < 0 || !url.endsWith("/taken") || strlen(TAKEN_TOKEN) == 0) {
    Serial.println("family: check secrets.h: TAKEN_URL should end in /prod/family-link/<link id>/taken and TAKEN_TOKEN hold the API key");
  }
  takenQueue = xQueueCreate(4, sizeof(TakenEvent));
  xTaskCreate(takenWorker, "family", 12288, nullptr, 1, nullptr);   // TLS needs a big stack
  Serial.println("family: the taken hook is on");
}

void tellFamily(int slot, int minute) {
  if (!hookOn || !takenQueue) return;
  TakenEvent ev = {(int8_t)slot, (int16_t)(timeSet ? minute : -1)};
  if (xQueueSend(takenQueue, &ev, 0) != pdTRUE) Serial.println("family: too many waiting, this one is not sent");
}

const char *wifiStateName(wl_status_t s) {
  switch (s) {
    case WL_IDLE_STATUS:     return "connecting";
    case WL_NO_SSID_AVAIL:   return "hotspot not found: on, 2.4 GHz (Maximize Compatibility), name exact?";
    case WL_CONNECT_FAILED:  return "refused: password?";
    case WL_CONNECTION_LOST: return "connection lost";
    case WL_DISCONNECTED:    return "not connected";
    case WL_STOPPED:         return "stopped";
    default:                 return "other";
  }
}

// The 'n' console command. Never prints the WiFi name, the password, the URL or the key.
void printNet() {
  if (!wifiOn) {
    Serial.println("wifi: off (no WiFi name in secrets.h); the button works offline");
  } else if (WiFi.status() == WL_CONNECTED) {
    int rssi = WiFi.RSSI();
    Serial.printf("wifi: connected, IP %s, signal %d dBm (%s), channel %d\n", WiFi.localIP().toString().c_str(), rssi,
                  rssi >= -60 ? "good" : rssi >= -75 ? "fair" : "weak", WiFi.channel());
  } else {
    Serial.printf("wifi: not connected (%s); last reason: %s; next try within 30 s\n", wifiStateName(WiFi.status()),
                  wifiLastReason ? WiFi.STA.disconnectReasonName((wifi_err_reason_t)wifiLastReason) : "none yet");
  }
  if (ntpSynced) Serial.printf("internet time: synced, last %lu s ago\n", (millis() - ntpSyncedMs) / 1000);
  else Serial.printf("internet time: %s\n", ntpStarted ? "asked, no answer yet" : "not started (needs WiFi)");
  struct tm t;
  nowMinutes(t);
  if (timeSet) {
    Serial.printf("time now: %04d-%02d-%02d %02d:%02d:%02d Malaysia (from %s)\n", t.tm_year + 1900, t.tm_mon + 1, t.tm_mday,
                  t.tm_hour, t.tm_min, t.tm_sec, timeSource == TIME_INTERNET ? "the internet" : "the phone");
  } else {
    Serial.printf("time now: not known yet (counting %02d:%02d:%02d since power-on; no rings on time until it is)\n", t.tm_hour, t.tm_min, t.tm_sec);
  }
  if (!hookOn) Serial.println("family hook: off");
  else if (hookLastMs == 0) Serial.println("family hook: on, nothing sent yet");
  else Serial.printf("family hook: on, last answer %d %s (%s), %lu s ago\n", hookLastCode, hookLastStatus,
                     hookMeaning(hookLastCode, hookLastStatus), (millis() - hookLastMs) / 1000);
}

// ---------- the button ----------

void ring(int slot) {
  ringing = slot;
  spoken = 1;
  lastSpokenMs = millis();
  light(255, 140, 0);
  play(SLOT_NAMES[slot]);
}

void shortPress(int minute) {
  int slot = ringing >= 0 ? ringing : (STAGE_SLOT >= 0 ? STAGE_SLOT : slotNow(minute));
  if (slot < 0 && lastTaken >= 0 && millis() - lastTakenMs < AFTER_MIN * 60000UL) slot = lastTaken;
  if (slot < 0) {
    flash(0, 0, 255, 1);
    play("notyet");
    return;
  }
  if (takenAt[slot] >= 0) {
    flash(255, 0, 0, 3);
    play("already");        // the double-dose guard
    return;
  }
  takenAt[slot] = minute;
  lastTaken = slot;
  lastTakenMs = millis();
  ringing = -1;
  light(0, 255, 0);
  play("taken");
  tellFamily(slot, minute);   // only on the first press: "already taken" never tells the family again
  delay(600);
  light(0, 0, 0);
  publishLog();
}

// Demo: the next medicine time rings now (and can be shown again).
void longPress(int minute) {
  int slot = ringing >= 0 ? ringing : (STAGE_SLOT >= 0 ? STAGE_SLOT : slotNow(minute));
  if (slot < 0) slot = nextSlot(minute);
  if (slot < 0) slot = 0;
  takenAt[slot] = -1;
  ring(slot);
}

#if USE_DY_SV19T
// Test console over USB, for checking the wiring from a computer (not used by grandma):
// "t 5" plays track 5, "v 15" sets the volume (0-30), "s" asks the module what it is doing.
// Whatever the module answers is printed as hex ("module: AA 01 01 ..."), so a silent module can be told apart from a quiet speaker.
int dyRx = PIN_DY_RX, dyTx = PIN_DY_TX, dyBaud = 9600;
void testConsole() {
  if (dy.available()) {
    Serial.print("module:");
    while (dy.available()) Serial.printf(" %02X", dy.read());
    Serial.println();
  }
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line.length() == 0) return;
  char c = line[0];
  int n = line.substring(1).toInt();
  if (c == 't' && n >= 1 && n <= 24) {
    uint8_t data[2] = {0, (uint8_t)n};
    pinMode(PIN_DY_BUSY, INPUT);
    dySend(0x07, data, 2);
    Serial.printf("track %d\n", n);
    // Watch BUSY for 2 s: it goes low while the module plays (if CON3/BUSY is wired to GPIO16).
    int low = 0, samples = 0;
    for (unsigned long t0 = millis(); millis() - t0 < 2000; samples++, delay(10)) if (digitalRead(PIN_DY_BUSY) == LOW) low++;
    Serial.printf("busy: low %d of %d samples (%s)\n", low, samples, low > 5 ? "the module is playing" : "not playing, or GPIO16 not wired");
  } else if (c == 'v' && n >= 0 && n <= 30) {
    uint8_t v = n;
    dySend(0x13, &v, 1);
    Serial.printf("volume %d\n", n);
  } else if (c == 's') {
    dySend(0x01, nullptr, 0);
    Serial.println("asked the module its state");
  } else if (c == 'i') {
    // With the UART off and weak pull-downs on both lines: a line that still reads 1 is held high by the module
    // (its TX idles high, its RX usually has a pull-up), so 0 and 0 means the module has no power or no wires.
    dy.end();
    pinMode(dyRx, INPUT_PULLDOWN);
    pinMode(dyTx, INPUT_PULLDOWN);
    delay(5);
    Serial.printf("lines: GPIO%d=%d GPIO%d=%d (1 = held high by the module)\n", dyRx, digitalRead(dyRx), dyTx, digitalRead(dyTx));
    dy.begin(dyBaud, SERIAL_8N1, dyRx, dyTx);
  } else if (c == 'x') {
    int t = dyRx; dyRx = dyTx; dyTx = t;   // try the two wires the other way round, without moving them
    dy.end();
    dy.begin(dyBaud, SERIAL_8N1, dyRx, dyTx);
    Serial.printf("swapped: ESP32 now receives on GPIO%d and sends on GPIO%d\n", dyRx, dyTx);
  } else if (c == 'r') {
    // Read BUSY with a weak pull-down, then a weak pull-up: the same answer both times = something drives the line;
    // 0 then 1 = nothing is connected to GPIO16.
    pinMode(PIN_DY_BUSY, INPUT_PULLDOWN);
    delay(5);
    int a = digitalRead(PIN_DY_BUSY);
    pinMode(PIN_DY_BUSY, INPUT_PULLUP);
    delay(5);
    int b = digitalRead(PIN_DY_BUSY);
    pinMode(PIN_DY_BUSY, INPUT);
    Serial.printf("busy line: %d with pull-down, %d with pull-up (%s)\n", a, b,
                  a == b ? (a ? "held high" : "held low") : "not connected");
  } else if (c == 'w') {
    // Self-check: does the ESP32 really send on its TX pin? Read both wires while 40 zero bytes go out
    // (a zero byte keeps the line low for 9 of its 10 bits). Also shows whether the module's line ever moves.
    gpio_input_enable((gpio_num_t)dyTx);   // keeps the UART on the pin, only lets the pin be read too
    gpio_input_enable((gpio_num_t)dyRx);
    int txLow = 0, rxLow = 0, samples = 0;
    for (int i = 0; i < 40; i++) dy.write((uint8_t)0x00);
    unsigned long t0 = millis();
    while (millis() - t0 < 60) {
      if (gpio_get_level((gpio_num_t)dyTx) == 0) txLow++;
      if (gpio_get_level((gpio_num_t)dyRx) == 0) rxLow++;
      samples++;
      delayMicroseconds(20);
    }
    dy.flush();
    Serial.printf("while sending: GPIO%d (ESP32 TX) low %d of %d, GPIO%d (from module) low %d of %d\n",
                  dyTx, txLow, samples, dyRx, rxLow, samples);
  } else if (c == 'b' && n >= 1200) {
    dyBaud = n;   // try another speed (the DY modules normally use 9600)
    dy.end();
    dy.begin(dyBaud, SERIAL_8N1, dyRx, dyTx);
    Serial.printf("baud %d\n", dyBaud);
  } else if (c == 'k' && (n == 1 || n == 2)) {
    // A key press on the module's IO1 or IO2 (for its I/O modes, where those pins are inputs):
    // IO1 is the wire on GPIO18, IO2 the wire on GPIO17. Pulled low for 0.3 s, then the UART is back.
    int pin = (n == 1) ? PIN_DY_RX : PIN_DY_TX;
    dy.end();
    pinMode(pin, OUTPUT);
    digitalWrite(pin, LOW);
    delay(300);
    pinMode(pin, INPUT_PULLUP);
    delay(5);
    dy.begin(dyBaud, SERIAL_8N1, dyRx, dyTx);
    Serial.printf("pressed IO%d (GPIO%d) for 0.3 s\n", n, pin);
  } else if (c == 'n') {
    printNet();
  } else {
    Serial.println("commands: n (WiFi, internet time, family hook), t 1-24 (play a track), v 0-30 (volume), s (module state), i (line check), x (swap TX/RX), b 9600 (baud), k 1|2 (press IO1/IO2)");
  }
}
#else
void testConsole() {
  if (!Serial.available()) return;
  String line = Serial.readStringUntil('\n');
  line.trim();
  if (line == "n") printNet();
  else if (line.length() > 0) Serial.println("commands: n (WiFi, internet time, family hook)");
}
#endif

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(50);
  setenv("TZ", TZ_MALAYSIA, 1);   // Malaysian time from the start (the phone's time and the internet time both use it)
  tzset();
  pinMode(PIN_BUTTON, INPUT_PULLUP);
  pinMode(PIN_BOOT, INPUT_PULLUP);
  pinMode(PIN_LED, OUTPUT);
  light(0, 0, 0);
  loadClock();
#if USE_DY_SV19T
  dy.begin(9600, SERIAL_8N1, PIN_DY_RX, PIN_DY_TX);
  delay(800);                 // let the module read its card
  dySend(0x13, &VOLUME, 1);   // volume
  dySend(0x01, nullptr, 0);   // ask its state: an answer in the log means the wiring and UART mode are right
#else
  i2s.setPins(PIN_BCLK, PIN_LRC, PIN_DIN);
  if (!i2s.begin(I2S_MODE_STD, 22050, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO)) Serial.println("I2S failed");
#endif
  startBluetooth();
  startWifi();         // returns at once; connecting goes on in the background
  startTakenHook();
  flash(0, 255, 0, 2);
  Serial.println("Jam Ubat Button ready. Hold the button 2 s for a demo reminder. Type n for WiFi and time.");
  if (STAGE_LANG[0]) Serial.printf("voice: %s for the stage (STAGE_LANG), whatever the phone sends\n", STAGE_LANG);
  if (STAGE_SLOT >= 0) Serial.printf("stage: always %s (STAGE_SLOT), no rings by itself\n", SLOT_NAMES[STAGE_SLOT]);
  else Serial.printf("voice: %s (from the phone)\n", lang.c_str());
}

void loop() {
  struct tm t;
  int minute = nowMinutes(t);
  if (timeSet) newDayIfNeeded(t);

  if (pendingSynced) {
    pendingSynced = false;
    flash(0, 255, 0, 2);
    play("synced");
    publishLog();
  }

  // Ring at each medicine time that has not been taken (only once the time is known; never in stage mode).
  if (timeSet && ringing < 0 && STAGE_SLOT < 0) {
    for (int i = 0; i < 4; i++) {
      if (slotMin[i] == minute && takenAt[i] < 0 && t.tm_sec < 5) ring(i);
    }
  }
  if (ringing >= 0) {
    bool blink = (millis() / 500) % 2;
    light(blink ? 255 : 0, blink ? 140 : 0, 0);
    if (spoken < MAX_SPOKEN && millis() - lastSpokenMs > REPEAT_MIN * 60000UL) {
      spoken++;
      lastSpokenMs = millis();
      play(SLOT_NAMES[ringing]);
    }
    if (timeSet && slotMin[ringing] >= 0 && minute > slotMin[ringing] + AFTER_MIN) {
      ringing = -1;   // the window is over; the light stops
      light(0, 0, 0);
    }
  }

  // The button: short press = taken; hold 2 s = demo reminder.
  if (digitalRead(PIN_BUTTON) == LOW || digitalRead(PIN_BOOT) == LOW) {
    unsigned long start = millis();
    while ((digitalRead(PIN_BUTTON) == LOW || digitalRead(PIN_BOOT) == LOW) && millis() - start < LONG_PRESS_MS) delay(10);
    if (millis() - start >= LONG_PRESS_MS) {
      longPress(minute);
      while (digitalRead(PIN_BUTTON) == LOW || digitalRead(PIN_BOOT) == LOW) delay(10);
    } else if (millis() - start > 40) {
      shortPress(minute);
    }
  }
  wifiTick();
  testConsole();
  delay(20);
}
