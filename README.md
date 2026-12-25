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

### 🎬 Çalışma Demosu Videosu

<p align="center">
  <video src="https://raw.githubusercontent.com/ardakbal/LexusConveyorBeltManagementSystem/main/Gorsel_Materyaller/VID-20261225-WA0004.mp4" controls width="720"></video>
  <br/>
  <em>Video doğrudan oynatılmazsa indirmek/izlemek için: <a href="Gorsel_Materyaller/VID-20261225-WA0004.mp4">VID-20261225-WA0004.mp4</a></em>
</p>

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

## 🛠️ Prototip Yapım Süreci ve Fotoğraf Galerisi

| Şasi ve Tambur Hazırlığı | Siyah Konveyör Bandı Montajı | Elektronik ve Mekanik Entegrasyon | Kutu Uyarı LED'leri |
| :---: | :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261217_150715.jpg" width="200"/> | <img src="Gorsel_Materyaller/20261217_190352.jpg" width="200"/> | <img src="Gorsel_Materyaller/20261223_180806.jpg" width="200"/> | <img src="Gorsel_Materyaller/20261225_132037.jpg" width="200"/> |

<details>
<summary><b>📸 Tüm Prototip ve Sunum Fotoğraflarını Göster</b></summary>
<br/>

| Üst Görünüm (Kapaklı) | Devre Yakın Çekim | Sunum Günü |
| :---: | :---: | :---: |
| <img src="Gorsel_Materyaller/20261225_131906.jpg" width="260"/> | <img src="Gorsel_Materyaller/20261225_131808.jpg" width="260"/> | <img src="Gorsel_Materyaller/20261225_103307.jpg" width="260"/> |

</details>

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
