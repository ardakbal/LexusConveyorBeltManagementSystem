"""
Çift Yönlü NodeMCU ESP8266 Yerel Wi-Fi (HTTP REST) İletişim Modülü
1. Python -> NodeMCU (Anlık Komut Gönderimi):
   - Plastik tespiti : GET /atik?tur=P   (Servo 145°, Kırmızı LED D5, Sarı LED D8)
   - Kağıt tespiti   : GET /atik?tur=K   (Servo 110°, Kırmızı LED D6, Sarı LED D8)
   - DC Motor hızı   : GET /motor?hiz=X  (0=Dur, 100-255=Çalış, Yeşil LED D0)
   - Kutu sıfırlama  : GET /sifirla      (Sayaçları 0 yapar, sabit Kırmızı LED'leri söndürür)
   - Sayaç senkron   : GET /sayac?p=..&k=..&m=..&limit=..
2. NodeMCU -> Python (Anlık "METAL" Bildirimi):
   - Yerel HTTP Dinleyici (Port 5050: GET /metal?id=X&a0=Y) ile ~10 ms gecikmeyle yakalar.
   - Ayrıca Windows Güvenlik Duvarı portu engellese bile /durum yoklamasındaki
     metal_olay_id ile tekilleştirilmiş (exact-once) yedek yakalama sağlar.
"""

import json
import queue
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import config


class _MetalNotifyHandler(BaseHTTPRequestHandler):
    """NodeMCU'dan gelen GET /metal?id=...&a0=... bildirimlerini karşılar."""

    parent_client = None

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/metal":
            params = urllib.parse.parse_qs(parsed.query)
            event_id = int(params.get("id", ["0"])[0] or 0)
            a0_val = int(params.get("a0", ["900"])[0] or 900)

            if self.parent_client is not None:
                self.parent_client._handle_metal_event(event_id, a0_val, source="push")

            body = b'{"sonuc":"ok","algilandi":"METAL"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b'{"sonuc":"hazir"}')

    def log_message(self, format, *args):
        # Konsolu HTTP erişim loglarıyla kirletme
        return


class NodeMCUWiFiClient:
    """NodeMCU ile çift yönlü, tamamen asenkron Wi-Fi HTTP yöneticisi."""

    def __init__(
        self,
        host=config.NODEMCU_HOST,
        port=config.NODEMCU_PORT,
        timeout=config.NODEMCU_TIMEOUT,
        listener_port=config.PYTHON_LISTENER_PORT,
        enabled=config.NODEMCU_WIFI_ENABLED,
        on_metal_detected=None,
    ):
        self.host = (host or "").strip().replace("http://", "").replace("https://", "").rstrip("/")
        self.port = int(port)
        self.timeout = float(timeout)
        self.listener_port = int(listener_port)
        self.enabled = bool(enabled and self.host)
        self.on_metal_detected = on_metal_detected

        self.connected = False
        self.last_status = "BEKLIYOR" if self.enabled else "KAPALI"
        self.motor_speed = 0
        self.node_metal_locked = False

        self._cmd_queue = queue.Queue()
        self._stop_event = threading.Event()
        self._metal_lock = threading.Lock()
        self._last_metal_event_id = None
        self._handshake_done = False

        self._cmd_worker = None
        self._poll_worker = None
        self._http_server = None
        self._server_thread = None

        if self.enabled:
            self._start_local_listener()
            print(f"[NODEMCU WI-FI] Hedef -> http://{self.host}:{self.port}")
            self._cmd_worker = threading.Thread(target=self._command_loop, daemon=True)
            self._cmd_worker.start()
            self._poll_worker = threading.Thread(target=self._status_poll_loop, daemon=True)
            self._poll_worker.start()
        else:
            print("[NODEMCU WI-FI] Devre disi.")

    def _start_local_listener(self):
        """NodeMCU'nun anında 'METAL' bildirimi göndereceği yerel HTTP sunucusunu açar."""
        try:
            handler_cls = type(
                "BoundMetalHandler",
                (_MetalNotifyHandler,),
                {"parent_client": self},
            )
            self._http_server = ThreadingHTTPServer(("0.0.0.0", self.listener_port), handler_cls)
            self._server_thread = threading.Thread(
                target=self._http_server.serve_forever, daemon=True
            )
            self._server_thread.start()
            print(f"[PYTHON DINLEYICI] NodeMCU METAL bildirim portu acik -> Port {self.listener_port}")
        except Exception as exc:
            print(f"[PYTHON DINLEYICI UYARI] Port {self.listener_port} acilamadi ({exc}). Yedek /durum takibi aktif.")

    def _handle_metal_event(self, event_id: int, a0_val: int, source: str):
        """Hem HTTP Push hem /durum yoklamasından gelebilecek Metal olayını tekilleştirir."""
        should_trigger = False
        with self._metal_lock:
            if self._last_metal_event_id is None:
                # İlk bağlantıda NodeMCU'da eski sayaç varsa sadece referans al (eğer push ise tetikle)
                if source == "push" and event_id > 0:
                    self._last_metal_event_id = event_id
                    should_trigger = True
                else:
                    self._last_metal_event_id = event_id
            elif event_id > self._last_metal_event_id:
                self._last_metal_event_id = event_id
                should_trigger = True

        if should_trigger:
            self.last_status = "METAL(180)"
            print(f"[NODEMCU -> PYTHON] METAL BILDIRIMI ALINDI! (Olay #{event_id}, A0={a0_val}, Kaynak={source})")
            if callable(self.on_metal_detected):
                try:
                    self.on_metal_detected(event_id, a0_val)
                except Exception as exc:
                    print(f"[METAL CALLBACK HATA] {exc}")

    # ---------------------------------------------------------
    # DIŞA AÇIK ASENKRON KOMUT METOTLARI (0 ms bloklama)
    # ---------------------------------------------------------
    def trigger_servo(self, label: str):
        """'paper' -> /atik?tur=K (110°), 'plastic' -> /atik?tur=P (145°) komutunu hemen yollar."""
        if not self.enabled:
            return
        if label == "plastic":
            self._cmd_queue.put(("atik", "/atik?tur=P"))
        elif label == "paper":
            self._cmd_queue.put(("atik", "/atik?tur=K"))

    def set_motor_speed(self, speed: int):
        """L298N DC motor PWM hızını (0 = dur, 100-255 = çalış) gönderir."""
        if not self.enabled:
            return
        clamped = max(0, min(255, int(speed)))
        self._cmd_queue.put(("motor", f"/motor?hiz={clamped}"))

    def reset_bins(self, tur: str = ""):
        """NodeMCU kutu sayaçlarını ve sabit yanan kırmızı LED'leri sıfırlar."""
        if not self.enabled:
            return
        path = f"/sifirla?tur={tur}" if tur else "/sifirla"
        self._cmd_queue.put(("sifirla", path))

    def sync_bins(self, plastik: int, kagit: int, metal: int, limit: int = 10):
        """Başlangıçta Firebase'deki mevcut kova doluluklarını NodeMCU LED'leriyle eşitler."""
        if not self.enabled:
            return
        path = f"/sayac?p={int(plastik)}&k={int(kagit)}&m={int(metal)}&limit={int(limit)}"
        self._cmd_queue.put(("sayac", path))

    # ---------------------------------------------------------
    # ARKA PLAN İŞÇİ DÖNGÜLERİ
    # ---------------------------------------------------------
    def _command_loop(self):
        while not self._stop_event.is_set() or not self._cmd_queue.empty():
            try:
                cmd_type, path = self._cmd_queue.get(timeout=0.05)
            except queue.Empty:
                continue

            info = self._http_get_json(path)
            if info is not None:
                aci = info.get("aci", 180)
                sonuc = info.get("sonuc", "ok")
                self.motor_speed = int(info.get("motor_hizi", self.motor_speed))
                if cmd_type == "atik":
                    if sonuc == "metal_kilitli":
                        self.last_status = "METAL(180)"
                        print("[NODEMCU WI-FI] Metal onceligi aktif -> Kamera komutu NodeMCU tarafindan yoksayildi.")
                    else:
                        self.last_status = f"{aci}deg"
                        print(f"[NODEMCU WI-FI ->] {path} basarili -> Servo {aci} derece.")
                elif cmd_type == "motor":
                    print(f"[NODEMCU WI-FI ->] DC Motor hizi ayarlandi: {self.motor_speed}")
                elif cmd_type == "sifirla":
                    print(f"[NODEMCU WI-FI ->] Kutu sayaclari ve Kirmizi LED'ler sifirlandi ({path}).")

            self._cmd_queue.task_done()

    def _status_poll_loop(self):
        while not self._stop_event.is_set():
            path = (
                f"/baglan?port={self.listener_port}"
                if not self._handshake_done
                else "/durum"
            )
            info = self._http_get_json(path, quiet=True)
            if info is not None:
                if not self._handshake_done:
                    self._handshake_done = True
                    print(f"[NODEMCU WI-FI] Baglanti kuruldu! NodeMCU IP: {info.get('ip', self.host)}")

                self.node_metal_locked = bool(info.get("metal_kilit", False))
                self.motor_speed = int(info.get("motor_hizi", self.motor_speed))
                aci = info.get("aci", 180)
                gorev = info.get("gorev", "bekleme")
                self.last_status = "IDLE(180)" if gorev == "bekleme" else f"{gorev.upper()}({aci})"

                event_id = int(info.get("metal_olay_id", 0))
                a0_val = int(info.get("a0", 0))
                self._handle_metal_event(event_id, a0_val, source="poll")
            else:
                self._handshake_done = False

            time.sleep(config.NODEMCU_POLL_INTERVAL)

    def _http_get_json(self, path: str, quiet: bool = False):
        url = f"http://{self.host}:{self.port}{path}"
        req = urllib.request.Request(url, method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="ignore")
            self.connected = True
            return json.loads(raw)
        except urllib.error.URLError as exc:
            self.connected = False
            self.last_status = "BAGLANTI YOK"
            if not quiet:
                print(f"[NODEMCU WI-FI UYARI] {url} ulasilamadi ({exc.reason}).")
            return None
        except Exception as exc:
            if not quiet:
                print(f"[NODEMCU WI-FI HATA] {exc}")
            return None

    def close(self):
        self._stop_event.set()
        if self._http_server is not None:
            try:
                self._http_server.shutdown()
                self._http_server.server_close()
            except Exception:
                pass
        if self._cmd_worker and self._cmd_worker.is_alive():
            self._cmd_worker.join(timeout=1.5)
        if self.enabled:
            print("[NODEMCU WI-FI] Istemci kapatildi.")
