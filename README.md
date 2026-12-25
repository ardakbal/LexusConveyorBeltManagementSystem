# ♻️ LexusConveyorBeltManagementSystem

**Yapay Zeka (Edge AI) ve IoT Tabanlı Otonom Atık Ayrıştırma Konveyör Bant Yönetim Sistemi**

> **Sakarya Üniversitesi — BSM313 Nesnelerin İnterneti ve Uygulamaları Dersi (2026–2027 Güz)**  
> **Proje Ekibi:** Arda AKBAL & Mert İNCE

---

## 🎯 Proje Özeti

Bu proje, insan gücüne dayalı geleneksel atık ayrıştırmanın yüksek maliyet, düşük verimlilik ve iş sağlığı güvenliği (İSG) risklerini ortadan kaldırmak amacıyla geliştirilmiş **uçtan uca otonom bir atık ayrıştırma konveyör bandı** prototipidir.

Sistem; konveyör bant üzerindeki **Metal**, **Plastik** ve **Kağıt** atıkları gerçek zamanlı olarak algılar, yüksek torklu servo yönlendirme koluyla ilgili haznelere ayırır, kutu doluluklarını fiziksel LED'ler ve **MIT App Inventor** Android uygulaması üzerinden anlık takip eder.

<p align="center">
  <img src="Gorsel_Materyaller/20261225_131352.jpg" alt="Otonom Atık Ayrıştırma Konveyör Bandı - Son Prototip" width="750"/>
  <br/>
  <em>Tamamlanmış donanım prototipi: NodeMCU ESP8266, L298N, GA25-370 DC Motor, MG996R Servo, LJ18A3-8-Z/BY Metal Sensörü ve 5 Durum LED'i</em>
</p>

🎬 **Çalışma Demosu Videosu:** [İzlemek için indirebilirsiniz](Gorsel_Materyaller/Sunum.mp4)

---

## 🏗️ 3 Katmanlı Sistem Mimarisi

```text
[1. Donanım / Uç Katman]          [2. Edge AI & Ağ Geçidi]            [3. Bulut & Mobil Katman]
 NodeMCU ESP8266                   Python (OpenCV + TFLite)            Firebase Realtime Database
  ├─ A0 : Metal Sensörü (1. Aşama)  ├─ OBS Sanal Kamera (scrcpy)        ├─ /istatistik/tum_zamanlar
  ├─ D1 : MG996R Servo (0°/69°/79°) ├─ MOG2 Arka Plan + ID Takibi       ├─ /istatistik/loglar (epoch_ms)
  ├─ D2 : L298N DC Motor (PWM 75)   ├─ TrashNet MobileNetV2 TFLite      ├─ /kovalar/{tur}/{mevcut,limit}
  └─ D0,D5-D8 : 5 Durum LED'i       └─ Yerel HTTP Dinleyici (Port 5050) └─ /kontrol/{bant_calisiyor,durum}
          ▲                                     ▲                                   ▲
          └──── Yerel Wi-Fi HTTP REST (~15ms) ──┴──── Asenkron HTTPS / REST ────────┴──► MIT App Inventor
```

### Öne Çıkan Mühendislik Özellikleri
- **Sıfır `delay()` (Bloklamasız Gömülü Yazılım):** NodeMCU üzerindeki tüm zamanlamalar (sensör okuma, servo tutma, LED göz kırpma, Wi-Fi yeniden bağlanma) %100 `millis()` tabanlıdır.
- **1. Aşama Metal Önceliği:** Endüktif metal sensörü (`A0 > 500`) tetiklendiğinde NodeMCU bilgisayara sormadan servoyu anında metal açısına kilitler (`5000 ms`) ve Python'a yerel Wi-Fi üzerinden `"METAL"` bildirimi göndererek kamerayı 2 saniye baskılar.
- **Bant Renginden Bağımsız Edge AI:** OpenCV **MOG2** adaptif arka plan çıkarma + `CentroidTracker` (kalıcı ID) + Hugging Face **`ahmzakif/TrashNet-Classification`** kuantize MobileNetV2 **TFLite (XNNPACK)** modeli (~22 ms CPU çıkarımı) ve **5 karelik güven ağırlıklı oylama**.
- **Otomatik Taşma Koruması:** Herhangi bir hazne dolduğunda (`mevcut >= limit`) ilgili kırmızı LED sabit `HIGH` yanar ve DC konveyör motoru otomatik olarak durdurulur; mobil uygulamadan **"Kovayı Boşalt"** yapıldığında bant kaldığı yerden akmaya devam eder.

### 🔀 Sistem Akış Şeması

<p align="center">
  <img src="Gorsel_Materyaller/akis_semasi.png" alt="Sistem Akış Şeması" width="620"/>
  <br/>
  <em>Metal sensörü, görüntü işleme sınıflandırması, Firebase kaydı ve kova doluluk kontrolü akış diyagramı</em>
</p>

---

## 🤖 Yapay Zeka ve Görüntü İşleme Çıktıları

| Kağıt Tespiti (`PAPER` — %86.2) | Plastik Tespiti (`PLASTIC` — %99.7) |
| :---: | :---: |
| <img src="Gorsel_Materyaller/ss1.png" alt="Kağıt Tespiti ve MOG2 Maskesi" width="420"/> | <img src="Gorsel_Materyaller/ss2.png" alt="Plastik Tespiti ve MOG2 Maskesi" width="420"/> |

<p align="center">
  <img src="Gorsel_Materyaller/IMG-20261217-WA0022.jpg" alt="OpenCV ve Firebase Realtime Database Canlı Testi" width="680"/>
  <br/>
  <em>OpenCV canlı tespit penceresi ve Firebase Realtime Database anlık sayaç senkronizasyonu</em>
</p>

---

## 📱 Mobil Uygulama Arayüzü (MIT App Inventor)

Android uygulaması `FirebaseDB` bileşeni ile Firebase Realtime Database üzerinden gerçek zamanlı haberleşir:

| Ana Menü | Bant ve Kova Yönetimi | Zaman Bazlı İstatistikler |
| :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/IMG-20261218-WA0000.jpg" alt="MIT App Inventor Ana Menü" width="240"/> | <img src="Gorsel_Materyaller/IMG-20261218-WA0007.jpg" alt="Bant ve Kova Yönetimi" width="240"/> | <img src="Gorsel_Materyaller/IMG-20261218-WA0004.jpg" alt="İstatistikler ve Sütun Grafiği" width="240"/> |

- **Bant Yönetimi:** Konveyör bandı uzaktan başlatma/durdurma, kova doluluk limitlerini güncelleme ve tek tuşla **Kovayı Boşalt** (NodeMCU LED sıfırlama).
- **İstatistikler:** `/istatistik/loglar` zaman damgaları üzerinden Günlük, Haftalık, Aylık, Yıllık ve Tüm Zamanlar dağılımı ile dinamik sütun grafiği.

---

## 🔌 Donanım Bileşenleri ve Kesin NodeMCU Pin Haritası

| NodeMCU Pini | Bağlı Bileşen | Görevi ve Kalibrasyon Değeri |
| :--- | :--- | :--- |
| `A0` | **LJ18A3-8-Z/BY** Endüktif Metal Sensörü | 4×330 Ω gerilim bölücü (12V → 3.0V güvenli çıkış), Eşik: `500` |
| `D1` | **MG996R** Servo Motor (Metal Dişli) | `500–2500 µs` PWM; Default/Metal: `0°`, Plastik: `69°`, Kağıt: `79°` |
| `D2` | **L298N** `ENA` + **GA25-370** (12V 130 RPM) | `analogWriteRange(255)` PWM hız kontrolü (`0` = Dur, `75` = Kalibre Hız) |
| `D5` | Kırmızı LED 1 + 330 Ω | Plastik Kutusu (Tespit: 350 ms göz kırpma, `>= limit`: Sabit `HIGH`) |
| `D6` | Kırmızı LED 2 + 330 Ω | Kağıt Kutusu (Tespit: 350 ms göz kırpma, `>= limit`: Sabit `HIGH`) |
| `D7` | Kırmızı LED 3 + 330 Ω | Metal Kutusu (Tespit: 350 ms göz kırpma, `>= limit`: Sabit `HIGH`) |
| `D8` | Sarı LED + 330 Ω | Servo Aktif Göstergesi (Aktif yönlendirme süresince `HIGH`) |
| `D0` | Yeşil LED + 330 Ω | DC Motor Aktif Göstergesi (Bant dönerken `HIGH`) |

> **Gerilim Bölücü Hesabı:** $R_1 = 3 \times 330\,\Omega = 990\,\Omega$ (üst kol) ve $R_2 = 330\,\Omega$ (alt kol) ile $V_{out} = 12\text{V} \times \frac{330}{990 + 330} = 3.0\text{V}$ elde edilerek ESP8266 `A0` girişi (maks. `3.3V`) güvenle korunmuştur. Tüm güç kaynakları ortak toprak (**Common GND**) hattında birleştirilmiştir.

### 📐 Elektronik Devre Bağlantı Şeması

<p align="center">
  <img src="Gorsel_Materyaller/devre.png" alt="Elektronik Devre Bağlantı Şeması" width="750"/>
  <br/>
  <em>NodeMCU ESP8266, L298N, GA25-370 DC Motor, MG996R Servo, LJ18A3-8-Z/BY Metal Sensörü (4×330 Ω gerilim bölücü) ve 5 LED devre şeması</em>
</p>

---

## 🌐 NodeMCU HTTP REST Uç Noktaları & Firebase Şeması

### NodeMCU Yerel REST API (`http://konveyor.local:80`)
- `GET /atik?tur=P` → Plastik yönlendirme (`69°`, `5000 ms`)
- `GET /atik?tur=K` → Kağıt yönlendirme (`79°`, `5000 ms`)
- `GET /motor?hiz=75` → DC motor hız kontrolü (`0–255`)
- `GET /sifirla` → Kutu sayaçlarını ve sabit kırmızı LED'leri sıfırla (`?tur=P|K|M` opsiyonel)
- `GET /durum` → Anlık servo açısı, motor hızı, `A0` değeri ve sayaç JSON özeti

### Firebase Realtime Database Şeması
```json
{
  "istatistik": {
    "loglar": [ { "tur": "metal", "zaman": 1765991760000 } ],
    "tum_zamanlar": { "kagit": 0, "metal": 0, "plastik": 0 }
  },
  "kontrol": {
    "bant_calisiyor": "false",
    "durum_mesaji": "Sistem Hazir"
  },
  "kovalar": {
    "kagit":   { "limit": 10, "mevcut": 0 },
    "metal":   { "limit": 10, "mevcut": 0 },
    "plastik": { "limit": 10, "mevcut": 0 }
  }
}
```

---

## 🛠️ Prototip Yapım Süreci ve Tüm Görsel Galeri

### 1. Aşama: Şasi, Tambur ve Konveyör Bandı İmalatı

| Şasi ve Tambur Kesimi | Tambur Yan Kapak Çizimi | Rulolar, Mil ve Motor Hazırlığı | Dönen Karton Tambur (1) |
| :---: | :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261217_150715.jpg" width="210"/><br/><sub>Oluklu mukavva şasi ve rulo tambur kesimi</sub> | <img src="Gorsel_Materyaller/20261217_150717.jpg" width="210"/><br/><sub>Tambur yan kapağının mukavva üzerine çizimi</sub> | <img src="Gorsel_Materyaller/20261217_150736.jpg" width="210"/><br/><sub>İki taşıyıcı rulo, ahşap mil, GA25-370 motor ve silikon</sub> | <img src="Gorsel_Materyaller/20261217_152351.jpg" width="210"/><br/><sub>Ahşap mil geçirilip sabitlenmiş karton tambur</sub> |

| Tambur Mil Merkezleme (2) | Siyah Konveyör Bandı Montajı | Bant ve Yan Duvar Yerleşimi | Bant Gerginlik Kontrolü |
| :---: | :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261217_152356.jpg" width="210"/><br/><sub>Tamburun mil üzerinde serbest dönüş testi</sub> | <img src="Gorsel_Materyaller/20261217_190352.jpg" width="210"/><br/><sub>Mat siyah Eva bant ve MG996R servo hazırlığı</sub> | <img src="Gorsel_Materyaller/20261217_190405.jpg" width="210"/><br/><sub>Siyah bandın şasi ve yan duvarlara hizalanması</sub> | <img src="Gorsel_Materyaller/20261217_190410.jpg" width="210"/><br/><sub>Konveyör bandı gerginlik ve hizalama kontrolü</sub> |

### 2. Aşama: Elektronik Devre, Motor Sürücü ve İlk Testler

| Elektronik Bileşen Yerleşimi | NodeMCU, L298N ve GA25-370 | İlk DC Motor Hız Testi | Gerilim Bölücü ve LED Dirençleri |
| :---: | :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261217_154352.jpg" width="210"/><br/><sub>NodeMCU, L298N, jumper kablolar ve metal sensörü</sub> | <img src="Gorsel_Materyaller/20261217_154358.jpg" width="210"/><br/><sub>GA25-370 (12V 130 RPM), L298N ve NodeMCU V3</sub> | <img src="Gorsel_Materyaller/20261217_163321.jpg" width="210"/><br/><sub>L298N ve DC motorun NodeMCU üzerinden ilk testi</sub> | <img src="Gorsel_Materyaller/20261217_201429.jpg" width="210"/><br/><sub>4×330 Ω gerilim bölücü (12V → 3.0V) ve LED dirençleri</sub> |

| İlk Entegre Sistem Testi | Tripodlu Kamera ve LED Testi | Son Mekanik ve Elektronik Montaj |
| :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/IMG-20261217-WA0055.jpg" width="280"/><br/><sub>Tripod kamera, metal sensörü, servo ve motor testi</sub> | <img src="Gorsel_Materyaller/IMG-20261217-WA0060.jpg" width="280"/><br/><sub>Telefon kamerası ve aktif durum LED'leriyle üstten test</sub> | <img src="Gorsel_Materyaller/20261223_180806.jpg" width="280"/><br/><sub>Servo, motor ve şasi parçalarının sıcak silikonla sabitlenmesi</sub> |

### 3. Aşama: Tamamlanan Prototip Detay Çekimleri ve Sunum Günü

| Servo Kolu ve Sarı LED (D8) | Yönlendirme Hattı Perspektifi | Prototip Üstten Genel Görünüm | Elektronik Kontrol Kutusu |
| :---: | :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261225_131402.jpg" width="210"/><br/><sub>MG996R servo, ahşap kol ve sarı aktiflik LED'i</sub> | <img src="Gorsel_Materyaller/20261225_131409.jpg" width="210"/><br/><sub>Yönlendirme bölgesi, kamera penceresi ve DC motor</sub> | <img src="Gorsel_Materyaller/20261225_131808.jpg" width="210"/><br/><sub>Kontrol kutusu, kamera köprüsü ve güç adaptörü</sub> | <img src="Gorsel_Materyaller/20261225_131812.jpg" width="210"/><br/><sub>NodeMCU, breadboard ve L298N'in kutu içi yerleşimi</sub> |

| L298N Sürücü Yakın Çekim | NodeMCU Pin & Direnç Detayı | Metal Sensörü & Yeşil LED (D0) | Kamera Köprüsü Kuş Bakışı |
| :---: | :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261225_131818.jpg" width="210"/><br/><sub>L298N 12V klemens ve PWM kontrol bağlantıları</sub> | <img src="Gorsel_Materyaller/20261225_131822.jpg" width="210"/><br/><sub>A0, D0, D1, D2, D5–D8 pinleri ve 4×330 Ω bölücü</sub> | <img src="Gorsel_Materyaller/20261225_131832.jpg" width="210"/><br/><sub>LJ18A3-8-Z/BY sensör konumu ve yeşil motor LED'i</sub> | <img src="Gorsel_Materyaller/20261225_131906.jpg" width="210"/><br/><sub>Üst kamera köprüsü ve optik görüş penceresi</sub> |

| Devre Kutusu Geniş Açı | DC Motor – Tambur Bağlantısı | Gizli Kablo Kanalı Detayı | Kutu Uyarı LED'leri (D5, D6) |
| :---: | :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261225_131927.jpg" width="210"/><br/><sub>Etiketli kablolama ve devre kutusu geniş açısı</sub> | <img src="Gorsel_Materyaller/20261225_131947.jpg" width="210"/><br/><sub>GA25-370 12V 130 RPM motorun mil bağlantısı</sub> | <img src="Gorsel_Materyaller/20261225_131958.jpg" width="210"/><br/><sub>Şasi içinden geçirilen düzenli LED kablo kanalı</sub> | <img src="Gorsel_Materyaller/20261225_132037.jpg" width="210"/><br/><sub>Plastik ve Kağıt kutuları için kırmızı uyarı LED'leri</sub> |

| Konveyör Hattı Yan Görünüm | Proje Sunum Günü |
| :---: | :---: |
| <img src="Gorsel_Materyaller/20261225_132051.jpg" width="380"/><br/><sub>Çalışma hattı, kamera açıklığı, DC motor ve servo yönlendirici kol</sub> | <img src="Gorsel_Materyaller/20261225_103307.jpg" width="380"/><br/><sub>Sakarya Üniversitesi BSM313 proje sunumu — Arda AKBAL & Mert İNCE</sub> |

---

## 📂 Proje Klasör Yapısı

```text
LexusConveyorBeltManagementSystem/
├── Arduino/
│   └── ServoMotor/
│       ├── WifiServoKontrol/
│       │   └── WifiServoKontrol.ino   # Ana birleşik NodeMCU yazılımı (delay'siz)
│       ├── DCMotor/                   # Bağımsız DC motor test kodu
│       ├── Kagit/                     # Bağımsız kağıt servo test kodu
│       ├── Metal/ & Metal2/           # Bağımsız metal sensörü test kodları
│       └── Plastik/                   # Bağımsız plastik servo test kodu
├── YapayZeka/
│   ├── trash_classification.py        # Ana Edge AI & IoT orkestratörü
│   ├── config.py                      # Merkezi sistem, eşik ve hız ayarları
│   ├── classifier.py                  # Hugging Face TrashNet TFLite (Paper/Plastic)
│   ├── detector.py                    # OpenCV MOG2 bant renginden bağımsız algılama
│   ├── tracker.py                     # CentroidTracker (kalıcı ID + 5 kare oylama)
│   ├── nodemcu_wifi.py                # Çift yönlü yerel Wi-Fi REST + Metal dinleyici
│   ├── firebase_rtdb.py               # Asenkron Firebase RTDB köprüsü & taşma koruması
│   ├── Webcam/webcam.py               # OBS Sanal Kamera modülü
│   └── requirements.txt               # Python kütüphane bağımlılıkları
├── Gorsel_Materyaller/                # Prototip, uygulama, AI çıktıları ve demo videosu
└── Rapor_Yazilim_Protokoller_Veri_Akisi.md
```

---

## 🚀 Kurulum ve Çalıştırma

### 1. NodeMCU (ESP8266)
1. Arduino IDE ile `Arduino/ServoMotor/WifiServoKontrol/WifiServoKontrol.ino` dosyasını açın.
2. `WLAN_SSID` ve `WLAN_PASSWORD` bilgilerini bilgisayarınızla aynı Wi-Fi ağı olacak şekilde düzenleyin.
3. Kart olarak **NodeMCU 1.0 (ESP-12E Module)** seçip yükleyin.

### 2. Python (Edge AI + Firebase)
1. Bağımlılıkları kurun:
   ```powershell
   pip install -r YapayZeka/requirements.txt
   ```
2. Telefon kamerasını `scrcpy` + **OBS Sanal Kamera** üzerinden aktif edin.
3. Sistemi başlatın:
   ```powershell
   python YapayZeka/trash_classification.py --nodemcu-ip konveyor.local
   ```
   *(mDNS desteklenmeyen ağlarda Seri Monitör'deki IP adresiyle `--nodemcu-ip 192.168.X.X` kullanabilirsiniz.)*
   - **Kısayollar:** `[B]` Arka planı yeniden kalibre et · `[M]` MOG2 maske penceresini aç/kapat · `[Q]` Çıkış
