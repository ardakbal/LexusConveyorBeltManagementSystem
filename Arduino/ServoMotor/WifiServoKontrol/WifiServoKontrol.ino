/********************************************************************
 * BSM313 Nesnelerin İnterneti ve Uygulamaları Dersi
 * AI-Powered Autonomous Waste Sorting Conveyor Belt Management System
 *
 * Tek Parça Birleşik NodeMCU (ESP8266) Donanım Yazılımı:
 *   - Wi-Fi HTTP REST Sunucusu + mDNS (konveyor.local) + Sabit IP Opsiyonu
 *   - A0 : LJ18A3-8-Z/BY Endüktif Metal Sensörü (Gerilim bölücü, Eşik: 500)
 *   - D1 : MG996R Yönlendirici Servo (Default: 0°, Plastik: 35°, Kağıt: 70°,
 * Metal: 0°)
 *   - D2 : L298N ENA DC Konveyör Motor PWM Kontrolü (0-255)
 *   - D5 : Kırmızı LED 1 (Plastik Kutusu - Tespit: Göz kırpma, >=10: Sabit
 * HIGH)
 *   - D6 : Kırmızı LED 2 (Kağıt Kutusu   - Tespit: Göz kırpma, >=10: Sabit
 * HIGH)
 *   - D7 : Kırmızı LED 3 (Metal Kutusu   - Tespit: Göz kırpma, >=10: Sabit
 * HIGH)
 *   - D8 : Sarı LED      (Servo Aktif Göstergesi)
 *   - D0 : Yeşil LED     (DC Motor Aktif Göstergesi)
 *
 * KURAL: Bu kodda HİÇBİR YERDE delay() KULLANILMAMIŞTIR.
 *        Tüm zamanlamalar %100 millis() tabanlıdır (non-blocking).
 ********************************************************************/

#include <ESP8266HTTPClient.h>
#include <ESP8266WebServer.h>
#include <ESP8266WiFi.h>
#include <ESP8266mDNS.h>
#include <Servo.h>
#include <WiFiClient.h>

// ==================================================================
// 1. KALİBRASYON VE SİSTEM SABİTLERİ (KOLAY AYAR BÖLÜMÜ)
// ==================================================================
#define WLAN_SSID "za"
#define WLAN_PASSWORD "12345689"
#define MDNS_ADRESI "konveyor" // http://konveyor.local
#define WEB_SUNUCU_PORT 80

// İsteğe bağlı Sabit IP (Hotspot alt ağınıza göre true yapıp
// düzenleyebilirsiniz)
#define SABIT_IP_KULLAN false
IPAddress YEREL_IP(192, 168, 43, 150);
IPAddress AG_GECIDI(192, 168, 43, 1);
IPAddress ALT_AG_MASKESI(255, 255, 255, 0);

// Servo Açıları (Derece) ve MG996R PWM Darbe Sınırları
#define SERVO_DEFAULT_ACI                                                      \
  0 // Bekleme (Default) açısı (0° -> Saat yönü tersi dönüş için başlangıç)
#define SERVO_PLASTIK_ACI                                                      \
  69 // Plastik yönlendirme açısı (0° -> 35° saat yönünün tersine)
#define SERVO_KAGIT_ACI                                                        \
  79 // Kağıt yönlendirme açısı   (0° -> 70° saat yönünün tersine)
#define SERVO_METAL_ACI 0 // Metal yönlendirme açısı   (düz geçiş)
#define SERVO_MIN_US 500
#define SERVO_MAX_US 2500

// Metal Sensörü ve Kutu Doluluk Eşikleri
#define METAL_ESIK_DEGER 500 // A0: Metal yok ~0-20, Metal var ~900
#define KUTU_DOLU_ESIK 10    // 10 atıkta ilgili kırmızı LED sabit yanar

// Zamanlama Sabitleri (Milisaniye - Tamamı millis() ile çalışır)
#define SERVO_TUTMA_SURESI 5000 // Plastik/Kağıt kolunun açık kalma süresi (ms)
#define METAL_KILIT_SURESI                                                     \
  5000 // Metal geçerken kamera komutlarını yoksayma süresi (ms)
#define METAL_OKUMA_ARALIGI 25 // A0 okuma periyodu (ms)
#define METAL_TEKRAR_KORUMA                                                    \
  1200                       // Aynı metal cismin çift sayılmasını önleme (ms)
#define LED_BLINK_SURESI 350 // Kırmızı LED tek sefer yanıp sönme süresi (ms)
#define WIFI_KONTROL_ARALIGI 1000 // Wi-Fi bağlantı durumu kontrol periyodu (ms)
#define WIFI_YENIDEN_DENEME                                                    \
  10000 // Kopma durumunda yeniden bağlanma periyodu (ms)
#define SERI_DURUM_ARALIGI 15000 // Seri porta periyodik IP/durum yazdırma (ms)

// ==================================================================
// 2. KESİN NODEMCU (ESP8266) PİN HARİTASI (D3, D4, RX, TX KULLANILMAZ)
// ==================================================================
#define PIN_METAL_SENSOR A0 // LJ18A3-8-Z/BY (Gerilim bölücü çıkışı)
#define PIN_SERVO D1        // MG996R PWM Sinyal
#define PIN_MOTOR_ENA D2    // L298N ENA PWM Hız Kontrolü (0-255)
#define PIN_LED_PLASTIK D5  // Kırmızı LED 1 (Plastik Kutusu)
#define PIN_LED_KAGIT D6    // Kırmızı LED 2 (Kağıt Kutusu)
#define PIN_LED_METAL D7    // Kırmızı LED 3 (Metal Kutusu)
#define PIN_LED_SERVO D8    // Sarı LED      (Servo Aktif Göstergesi)
#define PIN_LED_MOTOR D0    // Yeşil LED     (DC Motor Aktif Göstergesi)

// ==================================================================
// 3. GLOBAL NESNELER VE DURUM DEĞİŞKENLERİ
// ==================================================================
enum AktifGorev {
  GOREV_BEKLEME = 0,
  GOREV_PLASTIK = 1,
  GOREV_KAGIT = 2,
  GOREV_METAL = 3
};

Servo servoMotor;
ESP8266WebServer server(WEB_SUNUCU_PORT);

// Servo ve Motor Durumları
AktifGorev aktifGorev = GOREV_BEKLEME;
int mevcutServoAci = SERVO_DEFAULT_ACI;
int motorHizi = 0;
unsigned long gorevBaslangic = 0;
unsigned long metalKilitBitis = 0;

// Metal Sensörü Durumları
bool metalAlgilandi = false;
int sonA0Degeri = 0;
unsigned long sonMetalOkuma = 0;
unsigned long sonMetalTetik = 0;
unsigned long metalOlayId = 0;

// Kutu Sayaçları ve Kırmızı LED Zamanlayıcıları
int sayacPlastik = 0;
int sayacKagit = 0;
int sayacMetal = 0;
int kutuLimiti = KUTU_DOLU_ESIK;

bool blinkPlastikAktif = false;
bool blinkKagitAktif = false;
bool blinkMetalAktif = false;
unsigned long blinkPlastikBas = 0;
unsigned long blinkKagitBas = 0;
unsigned long blinkMetalBas = 0;

// Wi-Fi ve Python Dinleyici Bilgileri
bool wifiBagli = false;
bool sunucuBaslatildi = false;
bool mdnsBaslatildi = false;
unsigned long sonWifiKontrol = 0;
unsigned long sonWifiDeneme = 0;
unsigned long sonSeriRapor = 0;

IPAddress pythonIp;
uint16_t pythonPort = 5050;
bool pythonKayitli = false;
bool metalBildirimBekliyor = false;

// ==================================================================
// 4. YARDIMCI DONANIM FONKSİYONLARI
// ==================================================================
bool metalKilidiAktifMi() {
  return (metalKilitBitis > 0) && ((long)(metalKilitBitis - millis()) > 0);
}

const char *gorevMetni() {
  switch (aktifGorev) {
  case GOREV_PLASTIK:
    return "plastik";
  case GOREV_KAGIT:
    return "kagit";
  case GOREV_METAL:
    return "metal";
  default:
    return "bekleme";
  }
}

/* Kırmızı Kutu LED'lerini (Sabit Dolu veya Tek Göz Kırpma) Günceller */
void kirmiziLedleriYenile() {
  unsigned long simdi = millis();

  // D5 - Plastik Kırmızı LED
  if (sayacPlastik >= kutuLimiti) {
    blinkPlastikAktif = false;
    digitalWrite(PIN_LED_PLASTIK, HIGH);
  } else if (blinkPlastikAktif) {
    if (simdi - blinkPlastikBas >= LED_BLINK_SURESI) {
      blinkPlastikAktif = false;
      digitalWrite(PIN_LED_PLASTIK, LOW);
    } else {
      digitalWrite(PIN_LED_PLASTIK, HIGH);
    }
  } else {
    digitalWrite(PIN_LED_PLASTIK, LOW);
  }

  // D6 - Kağıt Kırmızı LED
  if (sayacKagit >= kutuLimiti) {
    blinkKagitAktif = false;
    digitalWrite(PIN_LED_KAGIT, HIGH);
  } else if (blinkKagitAktif) {
    if (simdi - blinkKagitBas >= LED_BLINK_SURESI) {
      blinkKagitAktif = false;
      digitalWrite(PIN_LED_KAGIT, LOW);
    } else {
      digitalWrite(PIN_LED_KAGIT, HIGH);
    }
  } else {
    digitalWrite(PIN_LED_KAGIT, LOW);
  }

  // D7 - Metal Kırmızı LED
  if (sayacMetal >= kutuLimiti) {
    blinkMetalAktif = false;
    digitalWrite(PIN_LED_METAL, HIGH);
  } else if (blinkMetalAktif) {
    if (simdi - blinkMetalBas >= LED_BLINK_SURESI) {
      blinkMetalAktif = false;
      digitalWrite(PIN_LED_METAL, LOW);
    } else {
      digitalWrite(PIN_LED_METAL, HIGH);
    }
  } else {
    digitalWrite(PIN_LED_METAL, LOW);
  }
}

/* İlgili Kutu Sayacını +1 Artırır ve Kırmızı LED'i Tetikler */
void kutuSayaciArtir(AktifGorev tur) {
  unsigned long simdi = millis();
  if (tur == GOREV_PLASTIK) {
    sayacPlastik++;
    blinkPlastikAktif = true;
    blinkPlastikBas = simdi;
  } else if (tur == GOREV_KAGIT) {
    sayacKagit++;
    blinkKagitAktif = true;
    blinkKagitBas = simdi;
  } else if (tur == GOREV_METAL) {
    sayacMetal++;
    blinkMetalAktif = true;
    blinkMetalBas = simdi;
  }
  kirmiziLedleriYenile();
}

/* Kutuları Sıfırlar (Tümü veya P / K / M) */
void kutulariSifirla(const String &tur) {
  String t = tur;
  t.toUpperCase();

  if (t == "P" || t == "PLASTIK") {
    sayacPlastik = 0;
    blinkPlastikAktif = false;
  } else if (t == "K" || t == "KAGIT") {
    sayacKagit = 0;
    blinkKagitAktif = false;
  } else if (t == "M" || t == "METAL") {
    sayacMetal = 0;
    blinkMetalAktif = false;
  } else {
    sayacPlastik = 0;
    sayacKagit = 0;
    sayacMetal = 0;
    blinkPlastikAktif = false;
    blinkKagitAktif = false;
    blinkMetalAktif = false;
  }
  kirmiziLedleriYenile();
  Serial.print(F("[KUTU] Sayaclar sifirlandi -> Hedef: "));
  Serial.println(t.length() > 0 ? t : "TUMU");
}

/* DC Motor Hızını (0-255) ve D0 Yeşil LED'i Ayarlar */
void motorHizAyarla(int yeniHiz) {
  if (yeniHiz < 0)
    yeniHiz = 0;
  if (yeniHiz > 255)
    yeniHiz = 255;

  motorHizi = yeniHiz;
  analogWrite(PIN_MOTOR_ENA, motorHizi);
  digitalWrite(PIN_LED_MOTOR, (motorHizi > 0) ? HIGH : LOW);

  Serial.print(F("[MOTOR] PWM Hiz: "));
  Serial.print(motorHizi);
  Serial.print(F(" | Yesil LED (D0): "));
  Serial.println((motorHizi > 0) ? F("HIGH") : F("LOW"));
}

/* Servo Açısını ve D8 Sarı LED'i Ayarlar */
void servoKonumAyarla(int hedefAci, AktifGorev yeniGorev) {
  aktifGorev = yeniGorev;
  gorevBaslangic = millis();

  if (mevcutServoAci != hedefAci) {
    servoMotor.write(hedefAci);
    mevcutServoAci = hedefAci;
  }

  // Sarı LED (D8): Default bekleme dışında (145°, 110° veya aktif Metal
  // yönlendirmesinde) HIGH
  bool servoAktif = (aktifGorev != GOREV_BEKLEME);
  digitalWrite(PIN_LED_SERVO, servoAktif ? HIGH : LOW);

  Serial.print(F("[SERVO] Gorev: "));
  Serial.print(gorevMetni());
  Serial.print(F(" | Aci: "));
  Serial.print(mevcutServoAci);
  Serial.print(F(" | Sari LED (D8): "));
  Serial.println(servoAktif ? F("HIGH") : F("LOW"));
}

/* Plastik (145°) veya Kağıt (110°) Yönlendirmesini Başlatır */
bool atikYonlendir(AktifGorev tur) {
  if (tur != GOREV_METAL && metalKilidiAktifMi()) {
    Serial.println(
        F("[ONCELIK] Metal gecisi aktif! Kamera komutu yoksayildi."));
    return false;
  }

  if (tur == GOREV_PLASTIK) {
    servoKonumAyarla(SERVO_PLASTIK_ACI, GOREV_PLASTIK);
    kutuSayaciArtir(GOREV_PLASTIK);
    return true;
  }
  if (tur == GOREV_KAGIT) {
    servoKonumAyarla(SERVO_KAGIT_ACI, GOREV_KAGIT);
    kutuSayaciArtir(GOREV_KAGIT);
    return true;
  }
  if (tur == GOREV_METAL) {
    metalKilitBitis = millis() + METAL_KILIT_SURESI;
    servoKonumAyarla(SERVO_METAL_ACI, GOREV_METAL);
    kutuSayaciArtir(GOREV_METAL);
    return true;
  }
  return false;
}

/* Servo Bekleme Süresi Bitince Default (180°) Konumuna ve D8 LOW'a Döndürür */
void servoZamanlayiciGuncelle() {
  unsigned long simdi = millis();

  if (aktifGorev == GOREV_METAL) {
    if ((long)(simdi - metalKilitBitis) >= 0) {
      metalKilitBitis = 0;
      servoKonumAyarla(SERVO_DEFAULT_ACI, GOREV_BEKLEME);
    }
  } else if (aktifGorev == GOREV_PLASTIK || aktifGorev == GOREV_KAGIT) {
    if (simdi - gorevBaslangic >= SERVO_TUTMA_SURESI) {
      servoKonumAyarla(SERVO_DEFAULT_ACI, GOREV_BEKLEME);
    }
  }
}

// ==================================================================
// 5. METAL SENSÖRÜ OKUMA VE PYTHON'A ANINDA "METAL" BİLDİRİMİ
// ==================================================================
void pythonIstemciKaydet() {
  IPAddress istemciIp = server.client().remoteIP();
  if (istemciIp[0] != 0) {
    pythonIp = istemciIp;
    pythonKayitli = true;
  }
}

void pythonaMetalBildir() {
  if (!wifiBagli || !pythonKayitli) {
    return;
  }

  WiFiClient client;
  HTTPClient http;
  client.setTimeout(150);
  http.setTimeout(150);

  String url = "http://" + pythonIp.toString() + ":" + String(pythonPort) +
               "/metal?id=" + String(metalOlayId) +
               "&a0=" + String(sonA0Degeri);

  if (http.begin(client, url)) {
    int kod = http.GET();
    http.end();
    Serial.print(F("[BILDIRIM -> PYTHON] METAL gonderildi (HTTP "));
    Serial.print(kod);
    Serial.println(F(")"));
  }
}

void metalSensorGuncelle() {
  unsigned long simdi = millis();
  if (simdi - sonMetalOkuma < METAL_OKUMA_ARALIGI) {
    return;
  }
  sonMetalOkuma = simdi;

  sonA0Degeri = analogRead(PIN_METAL_SENSOR);
  bool yeniDurum = (sonA0Degeri > METAL_ESIK_DEGER);

  // Yükselen kenar + tekrar koruma süresi: Metal sensör önünden geçerken 1 kez
  // tetikler
  if (yeniDurum && !metalAlgilandi &&
      (simdi - sonMetalTetik >= METAL_TEKRAR_KORUMA)) {
    sonMetalTetik = simdi;
    metalOlayId++;

    Serial.print(F("[METAL SENSORU] METAL TESPIT EDILDI! A0: "));
    Serial.print(sonA0Degeri);
    Serial.print(F(" | Olay ID: "));
    Serial.println(metalOlayId);

    // 1. Bilgisayara sormadan servoyu anında 180° yap ve kamera komutlarını
    // kilitle
    atikYonlendir(GOREV_METAL);

    // 2. Python'a Wi-Fi üzerinden anında "METAL" bildirimi gönder
    metalBildirimBekliyor = true;
  }

  metalAlgilandi = yeniDurum;

  if (metalBildirimBekliyor) {
    metalBildirimBekliyor = false;
    pythonaMetalBildir();
  }
}

// ==================================================================
// 6. HTTP REST SUNUCUSU (/atik, /motor, /sifirla, /sayac, /baglan, /durum)
// ==================================================================
void jsonDurumYaniti(int httpKod, const char *sonuc, const char *mesaj) {
  String json = "{";
  json += "\"sonuc\":\"" + String(sonuc) + "\",";
  json += "\"mesaj\":\"" + String(mesaj) + "\",";
  json += "\"gorev\":\"" + String(gorevMetni()) + "\",";
  json += "\"aci\":" + String(mevcutServoAci) + ",";
  json += "\"motor_hizi\":" + String(motorHizi) + ",";
  json += "\"metal_kilit\":" + String(metalKilidiAktifMi() ? "true" : "false") +
          ",";
  json += "\"metal_olay_id\":" + String(metalOlayId) + ",";
  json += "\"a0\":" + String(sonA0Degeri) + ",";
  json += "\"sayaclar\":{";
  json += "\"plastik\":" + String(sayacPlastik) + ",";
  json += "\"kagit\":" + String(sayacKagit) + ",";
  json += "\"metal\":" + String(sayacMetal) + ",";
  json += "\"limit\":" + String(kutuLimiti);
  json += "},";
  json += "\"ip\":\"" + WiFi.localIP().toString() + "\"";
  json += "}";

  server.send(httpKod, "application/json; charset=utf-8", json);
}

void httpRotalariTanimla() {
  // Ana sayfa ve durum sorgusu
  server.on("/", HTTP_GET, []() {
    pythonIstemciKaydet();
    jsonDurumYaniti(200, "ok", "Otonom Atik Ayristirma NodeMCU Hazir");
  });

  server.on("/durum", HTTP_GET, []() {
    pythonIstemciKaydet();
    jsonDurumYaniti(200, "ok", "Sistem durumu");
  });

  // Python başlangıç el sıkışması: Python dinleyici IP ve portunu kaydeder
  server.on("/baglan", HTTP_GET, []() {
    pythonIstemciKaydet();
    if (server.hasArg("port")) {
      int p = server.arg("port").toInt();
      if (p > 0 && p < 65536) {
        pythonPort = (uint16_t)p;
      }
    }
    Serial.print(F("[WIFI] Python istemcisi baglandi -> "));
    Serial.print(pythonIp);
    Serial.print(F(":"));
    Serial.println(pythonPort);
    jsonDurumYaniti(200, "ok", "Python istemcisi kaydedildi");
  });

  // Ana atık yönlendirme uç noktası: /atik?tur=P | K | M
  server.on("/atik", HTTP_GET, []() {
    pythonIstemciKaydet();
    String tur = server.arg("tur");
    tur.trim();
    tur.toUpperCase();

    if (tur == "P" || tur == "PLASTIK") {
      bool ok = atikYonlendir(GOREV_PLASTIK);
      jsonDurumYaniti(200, ok ? "ok" : "metal_kilitli",
                      ok ? "Plastik (145 derece)" : "Metal onceligi aktif");
    } else if (tur == "K" || tur == "KAGIT") {
      bool ok = atikYonlendir(GOREV_KAGIT);
      jsonDurumYaniti(200, ok ? "ok" : "metal_kilitli",
                      ok ? "Kagit (110 derece)" : "Metal onceligi aktif");
    } else if (tur == "M" || tur == "METAL") {
      atikYonlendir(GOREV_METAL);
      jsonDurumYaniti(200, "ok", "Metal (180 derece)");
    } else {
      jsonDurumYaniti(400, "hata",
                      "Gecersiz tur! /atik?tur=P veya /atik?tur=K kullanin");
    }
  });

  // Geriye dönük kısa rotalar (/plastik, /kagit)
  server.on("/plastik", HTTP_GET, []() {
    pythonIstemciKaydet();
    bool ok = atikYonlendir(GOREV_PLASTIK);
    jsonDurumYaniti(200, ok ? "ok" : "metal_kilitli",
                    ok ? "Plastik (145 derece)" : "Metal onceligi aktif");
  });

  server.on("/kagit", HTTP_GET, []() {
    pythonIstemciKaydet();
    bool ok = atikYonlendir(GOREV_KAGIT);
    jsonDurumYaniti(200, ok ? "ok" : "metal_kilitli",
                    ok ? "Kagit (110 derece)" : "Metal onceligi aktif");
  });

  // DC Konveyör Motor Kontrolü: /motor?hiz=0..255
  server.on("/motor", HTTP_GET, []() {
    pythonIstemciKaydet();
    if (!server.hasArg("hiz")) {
      jsonDurumYaniti(400, "hata",
                      "hiz parametresi eksik! Ornek: /motor?hiz=200");
      return;
    }
    int hiz = server.arg("hiz").toInt();
    motorHizAyarla(hiz);
    jsonDurumYaniti(200, "ok",
                    (motorHizi > 0) ? "DC motor calisiyor"
                                    : "DC motor durduruldu");
  });

  // Kutu Sayaçlarını Sıfırlama: /sifirla veya /sifirla?tur=P|K|M
  server.on("/sifirla", HTTP_GET, []() {
    pythonIstemciKaydet();
    String tur = server.hasArg("tur") ? server.arg("tur") : "";
    kutulariSifirla(tur);
    jsonDurumYaniti(200, "ok", "Kutu sayaclari sifirlandi");
  });

  // Firebase ile Başlangıç / Değişim Sayaç Senkronizasyonu:
  // /sayac?p=3&k=1&m=5&limit=10
  server.on("/sayac", HTTP_GET, []() {
    pythonIstemciKaydet();
    if (server.hasArg("p"))
      sayacPlastik = max(0, (int)server.arg("p").toInt());
    if (server.hasArg("k"))
      sayacKagit = max(0, (int)server.arg("k").toInt());
    if (server.hasArg("m"))
      sayacMetal = max(0, (int)server.arg("m").toInt());
    if (server.hasArg("limit")) {
      int lim = server.arg("limit").toInt();
      if (lim > 0)
        kutuLimiti = lim;
    }
    kirmiziLedleriYenile();
    jsonDurumYaniti(200, "ok", "Sayaclar senkronize edildi");
  });

  server.onNotFound([]() {
    jsonDurumYaniti(
        404, "hata",
        "Bilinmeyen rota! /atik, /motor, /sifirla, /durum kullanin");
  });
}

// ==================================================================
// 7. NON-BLOCKING (MILLIS TABANLI) WI-FI YÖNETİMİ
// ==================================================================
void wifiBaslatNonBlocking() {
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setSleepMode(WIFI_NONE_SLEEP); // Minimum HTTP gecikmesi için uyku kapalı
  WiFi.setAutoReconnect(true);

#if SABIT_IP_KULLAN
  WiFi.config(YEREL_IP, AG_GECIDI, ALT_AG_MASKESI);
#endif

  WiFi.begin(WLAN_SSID, WLAN_PASSWORD);
  sonWifiDeneme = millis();

  Serial.print(F("[WIFI] Ag baglantisi baslatildi -> SSID: "));
  Serial.println(WLAN_SSID);
}

void wifiDurumGuncelle() {
  unsigned long simdi = millis();
  if (simdi - sonWifiKontrol < WIFI_KONTROL_ARALIGI) {
    return;
  }
  sonWifiKontrol = simdi;

  bool simdiBagli = (WiFi.status() == WL_CONNECTED);

  if (simdiBagli && !wifiBagli) {
    wifiBagli = true;
    Serial.println();
    Serial.print(F("[WIFI] BAGLANDI! IP Adresi: "));
    Serial.print(WiFi.localIP());
    Serial.print(F(" | mDNS: http://"));
    Serial.print(MDNS_ADRESI);
    Serial.println(F(".local"));

    if (!mdnsBaslatildi) {
      mdnsBaslatildi = MDNS.begin(MDNS_ADRESI);
      if (mdnsBaslatildi) {
        MDNS.addService("http", "tcp", WEB_SUNUCU_PORT);
      }
    }

    if (!sunucuBaslatildi) {
      httpRotalariTanimla();
      server.begin();
      sunucuBaslatildi = true;
      Serial.println(F("[HTTP] REST Sunucusu Aktif (Port 80)."));
    }
  } else if (!simdiBagli) {
    if (wifiBagli) {
      wifiBagli = false;
      Serial.println(F("[WIFI] Baglanti koptu! Yeniden baglaniliyor..."));
    } else {
      Serial.print(F("[WIFI] Baglaniliyor ("));
      Serial.print(WLAN_SSID);
      Serial.println(F(")..."));
    }

    if (simdi - sonWifiDeneme >= WIFI_YENIDEN_DENEME) {
      sonWifiDeneme = simdi;
      WiFi.reconnect();
    }
  }

  // Seri Monitör sonradan açılsa bile IP adresinin görülmesi için periyodik
  // özet
  if (wifiBagli && (simdi - sonSeriRapor >= SERI_DURUM_ARALIGI)) {
    sonSeriRapor = simdi;
    Serial.print(F("[DURUM] IP: "));
    Serial.print(WiFi.localIP());
    Serial.print(F(" | A0: "));
    Serial.print(sonA0Degeri);
    Serial.print(F(" | Motor: "));
    Serial.print(motorHizi);
    Serial.print(F(" | P/K/M: "));
    Serial.print(sayacPlastik);
    Serial.print(F("/"));
    Serial.print(sayacKagit);
    Serial.print(F("/"));
    Serial.println(sayacMetal);
  }
}

// ==================================================================
// 8. SETUP VE ANA DÖNGÜ (SIFIR DELAY)
// ==================================================================
void setup() {
  Serial.begin(9600);

  // 1. Tüm LED pinlerini çıkış yap ve başlangıçta LOW olarak sabitle
  pinMode(PIN_LED_PLASTIK, OUTPUT);
  pinMode(PIN_LED_KAGIT, OUTPUT);
  pinMode(PIN_LED_METAL, OUTPUT);
  pinMode(PIN_LED_SERVO, OUTPUT);
  pinMode(PIN_LED_MOTOR, OUTPUT);

  digitalWrite(PIN_LED_PLASTIK, LOW);
  digitalWrite(PIN_LED_KAGIT, LOW);
  digitalWrite(PIN_LED_METAL, LOW);
  digitalWrite(PIN_LED_SERVO, LOW);
  digitalWrite(PIN_LED_MOTOR, LOW);

  // 2. DC Motor kapalı (0) başlat
  analogWriteRange(255);
  pinMode(PIN_MOTOR_ENA, OUTPUT);
  analogWrite(PIN_MOTOR_ENA, 0);
  motorHizi = 0;

  // 3. MG996R Servo default (180°) açıda başlat
  servoMotor.attach(PIN_SERVO, SERVO_MIN_US, SERVO_MAX_US);
  servoMotor.write(SERVO_DEFAULT_ACI);
  mevcutServoAci = SERVO_DEFAULT_ACI;
  aktifGorev = GOREV_BEKLEME;

  // 4. Metal sensörü girişi
  pinMode(PIN_METAL_SENSOR, INPUT);

  Serial.println();
  Serial.println(F("====================================================="));
  Serial.println(F("  Otonom Atik Ayristirma NodeMCU Sistemi Baslatildi  "));
  Serial.println(F("====================================================="));

  // 5. Bloklamayan Wi-Fi başlatma
  wifiBaslatNonBlocking();
}

void loop() {
  wifiDurumGuncelle(); // Non-blocking Wi-Fi bağlantı ve yeniden bağlanma takibi

  if (wifiBagli && sunucuBaslatildi) {
    server.handleClient(); // HTTP REST isteklerini işle (/atik, /motor,
                           // /sifirla, /durum)
    if (mdnsBaslatildi) {
      MDNS.update(); // konveyor.local mDNS yanıtlayıcısı
    }
  }

  metalSensorGuncelle(); // A0 > 500 metal kontrolü, 180° öncelik kilidi ve
                         // Python bildirimi
  servoZamanlayiciGuncelle(); // Yönlendirme süresi bitince 180° default açıya
                              // ve D8 LOW'a dönüş
  kirmiziLedleriYenile(); // Kırmızı LED göz kırpma ve >=10 sabit HIGH yönetimi
}
