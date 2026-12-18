# LexusConveyorBeltManagementSystem

Yapay zeka (Edge AI - MobileNetV2 TrashNet + OpenCV) ve NodeMCU (ESP8266) tabanlı, kablosuz (Yerel Wi-Fi HTTP REST + Firebase Realtime Database) otonom atık ayrıştırma konveyör bant sistemi.

## 1. Kesin NodeMCU (ESP8266) Pin Haritası
| Pin | Donanım Bileşeni | Açıklama |
| :--- | :--- | :--- |
| `A0` | LJ18A3-8-Z/BY Endüktif Metal Sensörü | Gerilim bölücü (3.0V güvenli çıkış), Eşik: `500` |
| `D1` | MG996R Servo Motor | Default: `180°`, Plastik: `145°`, Kağıt: `110°`, Metal: `180°` |
| `D2` | L298N `ENA` Pini | DC Motor PWM Hız Kontrolü (`0` = Dur, `100-255` = Hız) |
| `D5` | Kırmızı LED 1 | Plastik Kutusu (Tespit: Göz kırpma, `>=10`: Sabit `HIGH`) |
| `D6` | Kırmızı LED 2 | Kağıt Kutusu (Tespit: Göz kırpma, `>=10`: Sabit `HIGH`) |
| `D7` | Kırmızı LED 3 | Metal Kutusu (Tespit: Göz kırpma, `>=10`: Sabit `HIGH`) |
| `D8` | Sarı LED | Servo Aktif Göstergesi |
| `D0` | Yeşil LED | DC Motor Aktif Göstergesi |

## 2. NodeMCU HTTP REST Uç Noktaları
- `GET /atik?tur=P` → Plastik yönlendirme (`145°`)
- `GET /atik?tur=K` → Kağıt yönlendirme (`110°`)
- `GET /motor?hiz=200` → Konveyör bant hız kontrolü (`0–255`)
- `GET /sifirla` → Kutu sayaçlarını ve sabit kırmızı LED'leri sıfırla (`?tur=P|K|M` opsiyonel)
- `GET /durum` → Sistemin anlık JSON durumu

## 3. Çalıştırma
1. `Arduino/ServoMotor/WifiServoKontrol/WifiServoKontrol.ino` dosyasını Arduino IDE ile NodeMCU'ya yükleyin.
2. OBS Sanal Kamera açıkken Python uygulamasını başlatın:
   ```powershell
   python YapayZeka/trash_classification.py --nodemcu-ip konveyor.local
   ```
   *(veya Seri Monitör'de yazan IP adresi ile: `--nodemcu-ip 192.168.X.X`)*
