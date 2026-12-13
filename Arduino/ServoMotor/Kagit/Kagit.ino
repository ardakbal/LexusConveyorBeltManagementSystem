/*********************************************************
BSM313 Nesnelerin İnterneti ve Uygulamaları Dersi
AI-Powered Autonomous Waste Sorting Conveyor Belt
NodeMCU ESP8266 - Kağıt Tespiti ve MG996R Servo Kontrolü
*********************************************************/

/* Kütüphane Dosyaları */
#include <Servo.h>

/* Pin ve Açı Tanımları */
#define SERVO_PIN       D1   // MG996R sinyal ucu D1 (GPIO5) pinine bağlanacak
#define BASLANGIC_ACISI 180  // Servo başlangıç (bekleme) açısı
#define KAGIT_ACISI     110  // Kağıt tespit edildiğinde dönülecek açı (PDF mimarisinde 110°)

/* Nesne ve Değişken Tanımları */
Servo servoMotor;          // MG996R servo motor nesnesi
bool kagitTespiti = false; // Kağıt tespit durumu (true -> 110°, false -> 180°)
bool oncekiDurum = false;  // Gereksiz tekrar hareketi önlemek için önceki durum

/* Seri Porttan Gelen Veriyi Okuma Fonksiyonu */
void seriVeriOku() {
  if (Serial.available() > 0) {
    String gelenVeri = Serial.readStringUntil('\n');
    gelenVeri.trim();
    gelenVeri.toLowerCase();

    if (gelenVeri == "true" || gelenVeri == "1") {
      kagitTespiti = true;
    } else if (gelenVeri == "false" || gelenVeri == "0") {
      kagitTespiti = false;
    } else if (gelenVeri.length() > 0) {
      Serial.println("Gecersiz komut! 'true'/'1' veya 'false'/'0' gonderiniz.");
    }
  }
}

/* Servo Motor Kontrol Fonksiyonu */
void servoKontrol() {
  if (kagitTespiti != oncekiDurum) {
    oncekiDurum = kagitTespiti;

    if (kagitTespiti == true) {
      servoMotor.write(KAGIT_ACISI);
      Serial.print("Kagit tespiti: TRUE -> MG996R Servo ");
      Serial.print(KAGIT_ACISI);
      Serial.println(" dereceye donduruldu.");
    } else {
      servoMotor.write(BASLANGIC_ACISI);
      Serial.print("Kagit tespiti: FALSE -> MG996R Servo ");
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

  Serial.print("Kurulum Hazir - MG996R Servo Baslangic Konumunda (");
  Serial.print(BASLANGIC_ACISI);
  Serial.println(" derece)");
  Serial.println("Test icin Seri Monitor'den 'true' (veya '1') / 'false' (veya '0') gonderin.");
}

/* Ana (çalışan) fonksiyon */
void loop() {
  seriVeriOku();   // Seri porttan (PC/YOLOv8 veya Seri Monitör) kağıt tespit bilgisini oku
  servoKontrol();  // Tespit durumuna göre MG996R servoyu yönlendir
  delay(20);
}
