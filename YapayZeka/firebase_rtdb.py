"""
Firebase Realtime Database Çift Yönlü Köprü Modülü (MIT App Inventor & Web Uyumlu)
URL: https://otonomatikayristirma-default-rtdb.firebaseio.com

1. Yazma (Arka Plan Kuyruğu - Şemayı ASLA bozmaz, yeni alan eklemez):
   - Plastik / Kağıt / Metal tespit edildiğinde:
       * istatistik/tum_zamanlar/{plastik|kagit|metal} -> atomik +1
       * kovalar/{plastik|kagit|metal}/mevcut          -> atomik +1
       * kontrol/durum_mesaji                          -> anlamlı durum metni
       * istatistik/loglar                             -> {"tur": "...", "zaman": <epoch_ms>}
2. Okuma / Dinleme (Arka Plan Thread'i - MIT App Inventor string/bool tam uyumlu):
   - kontrol/bant_calisiyor ("true"/true/"false"/false) -> DC Motor Başlat / Durdur
   - (Varsa) kontrol/bant_hizi (0-255)                  -> DC Motor PWM Hız Değiştir
   - kovalar/{plastik|kagit|metal}/mevcut == 0 sıfırlaması (veya kontrol/sifirla) -> NodeMCU /sifirla
"""

import json
import queue
import threading
import time
import urllib.error
import urllib.request

import config


LABEL_TO_DB_KEY = {
    "paper": "kagit",
    "plastic": "plastik",
    "metal": "metal",
    "kagit": "kagit",
    "plastik": "plastik",
}


def _parse_bool(val) -> bool:
    """MIT App Inventor ('"true"', 'true', True, 1) değerlerini güvenle bool'a çevirir."""
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    if isinstance(val, str):
        cleaned = val.strip().strip('"').strip("'").lower()
        return cleaned in ("true", "1", "aktif", "acik", "on", "yes")
    return False


def _parse_int(val, default: int = 0) -> int:
    """MIT App Inventor ('"10"', '10', 10) değerlerini güvenle int'e çevirir."""
    if val is None or isinstance(val, bool):
        return default
    try:
        cleaned = str(val).strip().strip('"').strip("'")
        return int(float(cleaned))
    except (ValueError, TypeError):
        return default


class FirebaseBridge:
    """Firebase Realtime Database ile asenkron okuma/yazma köprüsü."""

    def __init__(
        self,
        db_url=config.FIREBASE_RTDB_URL,
        enabled=config.FIREBASE_ENABLED,
        poll_interval=config.FIREBASE_POLL_INTERVAL,
        on_motor_command=None,
        on_reset_command=None,
        on_initial_sync=None,
    ):
        self.db_url = (db_url or "").rstrip("/")
        self.enabled = bool(enabled and self.db_url)
        self.poll_interval = float(poll_interval)

        self.on_motor_command = on_motor_command
        self.on_reset_command = on_reset_command
        self.on_initial_sync = on_initial_sync

        self._write_queue = queue.Queue()
        self._stop_event = threading.Event()
        self._writer_thread = None
        self._poller_thread = None

        # Son bilinen kontrol ve kova durumları (gereksiz tekrar komutu önler)
        self._last_target_speed = None
        self._prev_bins = None
        self._initial_synced = False
        self._any_bin_full = False
        self._prev_any_bin_full = False
        self._full_bin_names = []

        if self.enabled:
            print(f"[FIREBASE] Realtime Database aktif -> {self.db_url}")
            self._writer_thread = threading.Thread(target=self._writer_loop, daemon=True)
            self._writer_thread.start()
            self._poller_thread = threading.Thread(target=self._poller_loop, daemon=True)
            self._poller_thread.start()
        else:
            print("[FIREBASE] Devre disi.")

    # ---------------------------------------------------------
    # ASENKRON YAZMA (TESPİT KAYDI)
    # ---------------------------------------------------------
    def record_detection(self, label: str):
        """'paper', 'plastic' veya 'metal' tespitini arka plan kuyruğuna ekler."""
        if not self.enabled:
            return
        db_key = LABEL_TO_DB_KEY.get(label)
        if not db_key:
            return
        epoch_ms = int(time.time() * 1000)
        self._write_queue.put((db_key, epoch_ms))

    def _writer_loop(self):
        while not self._stop_event.is_set() or not self._write_queue.empty():
            try:
                db_key, epoch_ms = self._write_queue.get(timeout=0.2)
            except queue.Empty:
                continue

            self._send_detection_to_rtdb(db_key, epoch_ms)
            self._write_queue.task_done()

    def _http_json(self, method: str, path: str, payload=None, quiet: bool = False):
        url = f"{self.db_url}/{path.lstrip('/')}.json" if path else f"{self.db_url}/.json"
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        headers = {"Content-Type": "application/json"} if data is not None else {}
        req = urllib.request.Request(url, data=data, headers=headers, method=method)

        try:
            with urllib.request.urlopen(req, timeout=5) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
            return json.loads(raw) if raw else None
        except urllib.error.HTTPError as exc:
            if not quiet:
                print(f"[FIREBASE HATA] HTTP {exc.code}: {exc.reason} ({url})")
            return None
        except Exception as exc:
            if not quiet:
                print(f"[FIREBASE HATA] Baglanti hatasi: {exc}")
            return None

    def _send_detection_to_rtdb(self, db_key: str, epoch_ms: int):
        """Mevcut şemayı koruyarak sayaçları +1 artırır ve istatistik/loglar'a kayıt ekler."""
        durum_haritasi = {
            "plastik": "Son Tespit: Plastik",
            "kagit": "Son Tespit: Kagit",
            "metal": "Son Tespit: Metal",
        }

        patch_payload = {
            f"istatistik/tum_zamanlar/{db_key}": {".sv": {"increment": 1}},
            f"kovalar/{db_key}/mevcut": {".sv": {"increment": 1}},
            "kontrol/durum_mesaji": durum_haritasi.get(db_key, "Sistem Calisiyor"),
        }
        res = self._http_json("PATCH", "", patch_payload)

        # istatistik/loglar altına {"tur": "...", "zaman": 1765...} ekle
        log_entry = {"tur": db_key, "zaman": epoch_ms}
        self._http_json("POST", "istatistik/loglar", log_entry)

        if res is not None:
            # Yerel kova önbelleğini de güncel tut ki yanlışlıkla "0'a düştü" sanmasın
            if self._prev_bins is not None and db_key in self._prev_bins:
                self._prev_bins[db_key] += 1
            print(
                f"[FIREBASE ->] {db_key.upper()} kaydedildi "
                f"(tum_zamanlar/{db_key} +1, kovalar/{db_key}/mevcut +1, loglar eklendi)"
            )

    # ---------------------------------------------------------
    # ASENKRON DİNLEME (MOBİL / WEB KOMUTLARI -> NODEMCU)
    # ---------------------------------------------------------
    def _poller_loop(self):
        while not self._stop_event.is_set():
            kovalar = self._http_json("GET", "kovalar", quiet=True)
            kontrol = self._http_json("GET", "kontrol", quiet=True)

            # Önce kovaları işle (herhangi bir kova doluysa motoru otomatik durdurma bilgisini güncelle)
            if isinstance(kovalar, dict):
                self._process_kovalar(kovalar)

            if isinstance(kontrol, dict):
                self._process_kontrol(kontrol)

            time.sleep(self.poll_interval)

    def _process_kontrol(self, kontrol: dict):
        bant_aktif = _parse_bool(kontrol.get("bant_calisiyor", False))

        # Şemada bant_hizi varsa onu kullan, yoksa varsayılan PWM hızı (config.DEFAULT_MOTOR_SPEED) kullan
        if "bant_hizi" in kontrol:
            istenen_hiz = _parse_int(kontrol.get("bant_hizi"), config.DEFAULT_MOTOR_SPEED)
            istenen_hiz = max(0, min(255, istenen_hiz))
        else:
            istenen_hiz = config.DEFAULT_MOTOR_SPEED

        # Herhangi bir kova limitine ulaştıysa (mevcut >= limit) DC motoru otomatik durdur;
        # kova boşaltıldığında ve bant_calisiyor=true ise otomatik devam et
        hedef_motor_hizi = 0 if self._any_bin_full else (istenen_hiz if bant_aktif else 0)

        if self._last_target_speed is None or hedef_motor_hizi != self._last_target_speed:
            self._last_target_speed = hedef_motor_hizi
            if self._any_bin_full:
                dolu_txt = ", ".join(self._full_bin_names)
                print(
                    f"[FIREBASE <-] KOVA DOLU ({dolu_txt})! "
                    f"DC Motor otomatik durduruluyor (PWM=0)."
                )
            else:
                print(
                    f"[FIREBASE <-] Bant kontrol: bant_calisiyor={bant_aktif} "
                    f"-> NodeMCU Motor PWM={hedef_motor_hizi}"
                )
            if callable(self.on_motor_command):
                try:
                    self.on_motor_command(hedef_motor_hizi)
                except Exception as exc:
                    print(f"[FIREBASE MOTOR CALLBACK HATA] {exc}")

        # Uygulama kontrol/sifirla bayrağı gönderdiyse tüm kovaları sıfırla
        if "sifirla" in kontrol and _parse_bool(kontrol.get("sifirla")):
            print("[FIREBASE <-] kontrol/sifirla komutu algilandi -> Tum kutular sifirlaniyor!")
            self._http_json(
                "PATCH",
                "",
                {
                    "kovalar/plastik/mevcut": 0,
                    "kovalar/kagit/mevcut": 0,
                    "kovalar/metal/mevcut": 0,
                    "kontrol/sifirla": False,
                    "kontrol/durum_mesaji": "Kutular Sifirlandi",
                },
            )
            if self._prev_bins is not None:
                self._prev_bins = {"plastik": 0, "kagit": 0, "metal": 0}
            if callable(self.on_reset_command):
                self.on_reset_command("")

    def _process_kovalar(self, kovalar: dict):
        p_node = kovalar.get("plastik") or {}
        k_node = kovalar.get("kagit") or {}
        m_node = kovalar.get("metal") or {}

        p_val = _parse_int(p_node.get("mevcut"), 0)
        k_val = _parse_int(k_node.get("mevcut"), 0)
        m_val = _parse_int(m_node.get("mevcut"), 0)

        p_lim = max(1, _parse_int(p_node.get("limit"), 10))
        k_lim = max(1, _parse_int(k_node.get("limit"), 10))
        m_lim = max(1, _parse_int(m_node.get("limit"), 10))
        lim_val = p_lim

        # Herhangi bir kova kendi limitine ulaştı mı kontrol et
        full_bins = []
        if p_val >= p_lim:
            full_bins.append("Plastik")
        if k_val >= k_lim:
            full_bins.append("Kagit")
        if m_val >= m_lim:
            full_bins.append("Metal")

        self._full_bin_names = full_bins
        self._any_bin_full = len(full_bins) > 0

        # Doluluk durum geçişinde Firebase durum mesajını güncelle (şemayı bozmadan)
        if self._any_bin_full and not self._prev_any_bin_full:
            self._http_json(
                "PATCH",
                "",
                {"kontrol/durum_mesaji": f"Kova Dolu ({', '.join(full_bins)})! Bant Durdu"},
                quiet=True,
            )
        elif not self._any_bin_full and self._prev_any_bin_full:
            self._http_json(
                "PATCH",
                "",
                {"kontrol/durum_mesaji": "Kova Bosaltildi - Sistem Hazir"},
                quiet=True,
            )
        self._prev_any_bin_full = self._any_bin_full

        current = {"plastik": p_val, "kagit": k_val, "metal": m_val}

        if not self._initial_synced:
            self._initial_synced = True
            self._prev_bins = dict(current)
            if callable(self.on_initial_sync):
                try:
                    self.on_initial_sync(p_val, k_val, m_val, lim_val)
                except Exception as exc:
                    print(f"[FIREBASE SYNC HATA] {exc}")
            return

        # Mobil/Web uygulamasından mevcut değeri 0 yapıldıysa ilgili kutunun LED ve sayacını sıfırla
        if self._prev_bins is not None and callable(self.on_reset_command):
            p_zeroed = self._prev_bins["plastik"] > 0 and p_val == 0
            k_zeroed = self._prev_bins["kagit"] > 0 and k_val == 0
            m_zeroed = self._prev_bins["metal"] > 0 and m_val == 0

            if p_zeroed and k_zeroed and m_zeroed:
                print("[FIREBASE <-] Tum kovalar 0 yapildi -> NodeMCU tum sayaclar sifirlaniyor.")
                self.on_reset_command("")
            else:
                if p_zeroed:
                    print("[FIREBASE <-] Plastik kovasi bosaltildi (0) -> NodeMCU D5 sifirlaniyor.")
                    self.on_reset_command("P")
                if k_zeroed:
                    print("[FIREBASE <-] Kagit kovasi bosaltildi (0) -> NodeMCU D6 sifirlaniyor.")
                    self.on_reset_command("K")
                if m_zeroed:
                    print("[FIREBASE <-] Metal kovasi bosaltildi (0) -> NodeMCU D7 sifirlaniyor.")
                    self.on_reset_command("M")

        self._prev_bins = dict(current)

    def close(self):
        self._stop_event.set()
        if self._writer_thread and self._writer_thread.is_alive():
            self._writer_thread.join(timeout=2.5)
        if self.enabled:
            print("[FIREBASE] Baglanti kapatildi.")
