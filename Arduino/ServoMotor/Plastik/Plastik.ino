/*********************************************************
BSM313 Nesnelerin İnterneti ve Uygulamaları Dersi
AI-Powered Autonomous Waste Sorting Conveyor Belt
NodeMCU ESP8266 - Plastik Tespiti ve MG996R Servo Kontrolü
*********************************************************/

/* Kütüphane Dosyaları */
#include <Servo.h>

/* Pin ve Açı Tanımları */
#define SERVO_PIN       D1   // MG996R sinyal ucu D1 (GPIO5) pinine bağlanacak
#define BASLANGIC_ACISI 180    // Servo başlangıç (bekleme) açısı
#define PLASTIK_ACISI   145  // Plastik tespit edildiğinde dönülecek açı (PDF mimarisinde 145°)

/* Nesne ve Değişken Tanımları */
Servo servoMotor;            // MG996R servo motor nesnesi
bool plastikTespiti = false; // Plastik tespit durumu (true -> 180°, false -> 0°)
bool oncekiDurum = false;    // Gereksiz tekrar hareketi önlemek için önceki durum

/* Seri Porttan Gelen Veriyi Okuma Fonksiyonu */
void seriVeriOku() {
  if (Serial.available() > 0) {
    String gelenVeri = Serial.readStringUntil('\n');
    gelenVeri.trim();
    gelenVeri.toLowerCase();

    if (gelenVeri == "true" || gelenVeri == "1") {
      plastikTespiti = true;
    } else if (gelenVeri == "false" || gelenVeri == "0") {
      plastikTespiti = false;
    } else if (gelenVeri.length() > 0) {
      Serial.println("Gecersiz komut! 'true'/'1' veya 'false'/'0' gonderiniz.");
    }
  }
}

/* Servo Motor Kontrol Fonksiyonu */
void servoKontrol() {
  if (plastikTespiti != oncekiDurum) {
    oncekiDurum = plastikTespiti;

    if (plastikTespiti == true) {
      servoMotor.write(PLASTIK_ACISI);
      Serial.print("Plastik tespiti: TRUE -> MG996R Servo ");
      Serial.print(PLASTIK_ACISI);
      Serial.println(" dereceye donduruldu.");
    } else {
      servoMotor.write(BASLANGIC_ACISI);
      Serial.print("Plastik tespiti: FALSE -> MG996R Servo ");
      Serial.print(BASLANGIC_ACISI);
      Serial.println(" dereceye (baslangic) dondu.");
    }
  }
}

void setup() {
  Serial.begin(9600);  // Seri haberleşme 9600 baud hızında başlatılıyor

  // MG996R için 500-2500 us darbe aralığı tam 0-180 derece dönüş sağlar
  servoMotor.attach(SERVO_PIN, 500, 2500);
  servoMotor.write(BASLANGIC_ACISI);
  delay(1000);         // Başlangıç konumuna yerleşmesi için kısa bekleme

  Serial.println("Kurulum Hazir - MG996R Servo Baslangic Konumunda (0 derece)");
  Serial.println("Test icin Seri Monitor'den 'true' (veya '1') / 'false' (veya '0') gonderin.");
}

/* Ana (çalışan) fonksiyon */
void loop() {
  seriVeriOku();   // Seri porttan (PC/YOLOv8 veya Seri Monitör) plastik tespit bilgisini oku
  servoKontrol();  // Tespit durumuna göre MG996R servoyu yönlendir
  delay(20);
}
