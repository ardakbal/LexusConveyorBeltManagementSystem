/*********************************************************
BSM313 Nesnelerin İnterneti ve Uygulamaları Dersi
AI-Powered Autonomous Waste Sorting Conveyor Belt
NodeMCU ESP8266 - LJ18A3-8-Z/BY Metal Tespiti ve MG996R Servo Kontrolü
*********************************************************/

/* Kütüphane Dosyaları */
#include <Servo.h>

/* Pin ve Açı Tanımları */
#define SERVO_PIN       D1   // MG996R sinyal ucu D1 (GPIO5) pinine bağlanacak
#define SENSOR_PIN      D2   // LJ18A3-8-Z/BY sinyal ucu D2 (GPIO4) pinine bağlanacak (3.3V gerilim bölücü ile!)
#define BASLANGIC_ACISI 0    // Servo başlangıç (bekleme) açısı (test için 0°)
#define METAL_ACISI     180  // Metal tespit edildiğinde dönülecek açı (180°)
#define SENSOR_TETIK    HIGH // LJ18A3-8-Z/BY (PNP - Normalde Açık): Metal varken HIGH verir

/* Nesne ve Değişken Tanımları */
Servo servoMotor;          // MG996R servo motor nesnesi
bool metalTespiti = false; // Metal tespit durumu (true -> 180°, false -> 0°)
bool oncekiDurum = false;  // Gereksiz tekrar hareketi önlemek için önceki durum

/* Metal Detektörü (LJ18A3-8-Z/BY) Okuma Fonksiyonu */
void sensorOku() {
  int sensorDegeri = digitalRead(SENSOR_PIN);
  metalTespiti = (sensorDegeri == SENSOR_TETIK);
}

/* Servo Motor Kontrol Fonksiyonu */
void servoKontrol() {
  if (metalTespiti != oncekiDurum) {
    oncekiDurum = metalTespiti;

    if (metalTespiti == true) {
      servoMotor.write(METAL_ACISI);
      Serial.print("Metal detektoru tetiklendi -> MG996R Servo ");
      Serial.print(METAL_ACISI);
      Serial.println(" dereceye donduruldu.");
    } else {
      servoMotor.write(BASLANGIC_ACISI);
      Serial.print("Metal tespiti sona erdi -> MG996R Servo ");
      Serial.print(BASLANGIC_ACISI);
      Serial.println(" dereceye (bekleme) dondu.");
    }
  }
}

void setup() {
  Serial.begin(9600);  // Seri haberleşme 9600 baud hızında başlatılıyor

  // LJ18A3-8-Z/BY PNP NO sensör için giriş modu (harici pull-down / gerilim bölücü kullanılmalıdır)
  pinMode(SENSOR_PIN, INPUT);

  // MG996R için 500-2500 us darbe aralığı tam 0-180 derece dönüş sağlar
  servoMotor.attach(SERVO_PIN, 500, 2500);
  servoMotor.write(BASLANGIC_ACISI);
  delay(1000);         // Başlangıç konumuna yerleşmesi için kısa bekleme

  Serial.print("Kurulum Hazir - MG996R Servo Bekleme Konumunda (");
  Serial.print(BASLANGIC_ACISI);
  Serial.println(" derece)");
  Serial.println("LJ18A3-8-Z/BY metal detektoru dinleniyor...");
}

/* Ana (çalışan) fonksiyon */
void loop() {
  sensorOku();     // Metal detektöründen gelen dijital sinyali oku
  servoKontrol();  // Sadece metal tespit edildiğinde servoyu döndür
  delay(20);
}
