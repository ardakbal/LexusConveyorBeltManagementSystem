"""
LexusConveyorBeltManagementSystem - Uçtan Uca Otonom Atık Ayrıştırma Sistemi
Mimari:
  1. OBS Sanal Kamera (Webcam/webcam.py) -> Canlı görüntü alımı
  2. OpenCV MOG2 (detector.py)           -> Bant renginden bağımsız bounding box tespiti
  3. CentroidTracker (tracker.py)        -> Kalıcı ID atama ve 5 kare oylaması
  4. TrashNet TFLite (classifier.py)     -> Paper / Plastic sınıflandırma
  5. NodeMCU Wi-Fi REST (nodemcu_wifi.py)->
       - Plastik -> /atik?tur=P (145°) | Kağıt -> /atik?tur=K (110°) [ÖNCE SERVO]
       - NodeMCU A0 > 500 Metal -> Python'a "METAL" bildirir, kamera 2 sn baskılanır
       - DC Motor (/motor?hiz=..) ve Kutu Sıfırlama (/sifirla)
  6. Firebase RTDB (firebase_rtdb.py)    ->
       - otonomatikayristirma şemasına uygun sayaç + log kaydı (arka plan thread)
       - MIT App Inventor / Web kontrol & kova sıfırlama dinleyicisi
  7. Yerel JSON (detections.json)        -> Asenkron arka plan kaydı (0 FPS kaybı)

Kullanım:
  python trash_classification.py --nodemcu-ip konveyor.local
  python trash_classification.py --nodemcu-ip 192.168.43.150 --camera 1
"""

import argparse
import json
import os
import queue
import sys
import threading
import time
from datetime import datetime, timezone

import cv2

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

import config
from Webcam.webcam import OBSCamera
from detector import ConveyorObjectDetector
from tracker import CentroidTracker
from classifier import TrashNetClassifier
from firebase_rtdb import FirebaseBridge
from nodemcu_wifi import NodeMCUWiFiClient


# Görselleştirme renkleri (BGR)
COLOR_PAPER = (0, 200, 0)         # Yeşil
COLOR_PLASTIC = (0, 165, 255)     # Turuncu
COLOR_ANALYZE = (255, 210, 0)     # Açık Mavi
COLOR_METAL = (0, 0, 230)         # Kırmızı


class AsyncLocalJsonLogger:
    """Asenkron arka plan iş parçacıklı yerel .json kaydedici (OpenCV'yi asla bekletmez)."""

    def __init__(self, json_path=config.OUTPUT_JSON_PATH):
        self.json_path = json_path
        self._lock = threading.Lock()
        self._queue = queue.Queue()
        self._stop_event = threading.Event()
        self.data = {
            "summary": {"paper": 0, "plastic": 0, "metal": 0, "total": 0},
            "detections": [],
        }
        self._load_existing()
        self._worker = threading.Thread(target=self._worker_loop, daemon=True)
        self._worker.start()

    def _load_existing(self):
        if os.path.isfile(self.json_path):
            try:
                with open(self.json_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict) and "detections" in loaded and "summary" in loaded:
                    s = loaded["summary"]
                    p = int(s.get("paper", 0))
                    pl = int(s.get("plastic", 0))
                    m = int(s.get("metal", 0))
                    self.data = {
                        "summary": {"paper": p, "plastic": pl, "metal": m, "total": p + pl + m},
                        "detections": [
                            d for d in loaded["detections"]
                            if d.get("label") in ("paper", "plastic", "metal")
                        ],
                    }
            except Exception:
                pass

    def add_detection(self, object_id, category, confidence, bbox):
        if category not in ("paper", "plastic", "metal"):
            return None

        record = {
            "object_id": int(object_id),
            "label": category,
            "confidence": round(float(confidence), 4),
            "bbox": {
                "x": int(bbox[0]),
                "y": int(bbox[1]),
                "w": int(bbox[2]),
                "h": int(bbox[3]),
            },
            "timestamp": datetime.now(timezone.utc).astimezone().isoformat(),
        }
        with self._lock:
            self.data["detections"].append(record)
            self.data["summary"][category] = self.data["summary"].get(category, 0) + 1
            self.data["summary"]["total"] += 1
            snapshot = json.dumps(self.data, ensure_ascii=False, indent=2)

        # Sadece en güncel JSON görüntüsünü yazmak için eski bekleyen yazımları temizle
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
                self._queue.task_done()
            except queue.Empty:
                break

        self._queue.put(snapshot)
        return record

    def get_summary(self) -> dict:
        with self._lock:
            return dict(self.data["summary"])

    def _worker_loop(self):
        while not self._stop_event.is_set() or not self._queue.empty():
            try:
                snapshot = self._queue.get(timeout=0.2)
            except queue.Empty:
                continue

            for attempt in range(5):
                try:
                    with open(self.json_path, "w", encoding="utf-8") as f:
                        f.write(snapshot)
                    break
                except (PermissionError, OSError):
                    time.sleep(0.05 * (attempt + 1))
            self._queue.task_done()

    def close(self):
        self._stop_event.set()
        if self._worker.is_alive():
            self._worker.join(timeout=2.0)


def parse_args():
    parser = argparse.ArgumentParser(
        description="Otonom Atik Ayristirma Konveyor Sistemi (Edge AI + NodeMCU Wi-Fi + Firebase)"
    )
    parser.add_argument(
        "--camera",
        type=int,
        default=config.CAMERA_INDEX,
        help=f"OBS Sanal Kamera indeksi (varsayilan: {config.CAMERA_INDEX})",
    )
    parser.add_argument(
        "--nodemcu-ip",
        type=str,
        default=config.NODEMCU_HOST,
        help=f"NodeMCU IP adresi veya mDNS adi (varsayilan: {config.NODEMCU_HOST})",
    )
    parser.add_argument(
        "--show-mask",
        action="store_true",
        help="OpenCV MOG2 on plan maskesi penceresini acar",
    )
    return parser.parse_args()


def draw_hud(frame, roi_box, objects, detector, fps, summary, nodemcu_client, metal_remaining):
    """Canlı OpenCV penceresine ROI, Bounding Box, ID, Metal Önceliği ve Durum Çubuğunu çizer."""
    h, w = frame.shape[:2]
    rx1, ry1, rx2, ry2 = roi_box

    if metal_remaining > 0:
        roi_color = COLOR_METAL
    elif detector.is_calibrated:
        roi_color = (0, 255, 255)
    else:
        roi_color = (0, 100, 255)

    cv2.rectangle(frame, (rx1, ry1), (rx2, ry2), roi_color, 2)

    if not detector.is_calibrated:
        progress = int((detector.frame_count / max(detector.calibration_frames, 1)) * 100)
        cv2.putText(
            frame,
            f"ARKA PLAN OGRENILIYOR... %{progress} (Banti bos tutun)",
            (rx1 + 10, ry1 + 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (0, 140, 255),
            2,
        )
    elif metal_remaining > 0:
        # Metal geçerken kameranın değerlendirme yapmadığını net olarak göster
        cv2.rectangle(frame, (rx1, ry1), (rx2, ry1 + 42), COLOR_METAL, -1)
        cv2.putText(
            frame,
            f"METAL ONCELIGI (180 deg) - KAMERA BASKILANDI ({metal_remaining:.1f} sn)",
            (rx1 + 10, ry1 + 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (255, 255, 255),
            2,
        )

    if metal_remaining <= 0:
        for oid, obj in objects.items():
            if obj.disappeared > 0:
                continue

            x, y, bw, bh = obj.bbox
            cx, cy = obj.centroid

            if obj.final_category == "paper":
                color = COLOR_PAPER
                label = f"ID #{oid} | PAPER -> 110 deg ({obj.final_confidence * 100:.1f}%)"
            elif obj.final_category == "plastic":
                color = COLOR_PLASTIC
                label = f"ID #{oid} | PLASTIC -> 145 deg ({obj.final_confidence * 100:.1f}%)"
            else:
                color = COLOR_ANALYZE
                label = f"ID #{oid} | ANALYZING ({len(obj.votes)}/{config.MIN_VOTES_TO_DECIDE})"

            cv2.rectangle(frame, (x, y), (x + bw, y + bh), color, 2)
            cv2.circle(frame, (cx, cy), 4, color, -1)

            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.52, 2)
            ly = max(y - 8, th + 40)
            cv2.rectangle(frame, (x, ly - th - 6), (x + tw + 8, ly + 4), color, -1)
            cv2.putText(
                frame,
                label,
                (x + 4, ly - 2),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.52,
                (0, 0, 0),
                2,
            )

    cv2.rectangle(frame, (0, 0), (w, 34), (25, 25, 25), -1)
    hud_text = (
        f"FPS:{fps:.1f} | P:{summary['plastic']} K:{summary['paper']} M:{summary['metal']} "
        f"| Servo:{nodemcu_client.last_status} | Motor:{nodemcu_client.motor_speed} | [B]Kalibre [Q]Cikis"
    )
    cv2.putText(
        frame,
        hud_text,
        (8, 22),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.46,
        (240, 240, 240),
        1,
    )


def main():
    args = parse_args()
    show_mask = args.show_mask

    print("==========================================================")
    print("  Otonom Atik Ayristirma Konveyor Sistemi (AI + IoT)      ")
    print("==========================================================")

    classifier = TrashNetClassifier(repo_id=config.HF_REPO_ID)
    json_logger = AsyncLocalJsonLogger(json_path=config.OUTPUT_JSON_PATH)
    print(f"[JSON] Kayit dosyasi: {config.OUTPUT_JSON_PATH}")

    detector = ConveyorObjectDetector(
        roi_ratios=(
            config.ROI_X1_RATIO,
            config.ROI_Y1_RATIO,
            config.ROI_X2_RATIO,
            config.ROI_Y2_RATIO,
        ),
        history=config.MOG2_HISTORY,
        var_threshold=config.MOG2_VAR_THRESHOLD,
        learning_rate=config.MOG2_LEARNING_RATE,
        calibration_frames=config.BG_CALIBRATION_FRAMES,
        min_area=config.MIN_CONTOUR_AREA,
        max_area=config.MAX_CONTOUR_AREA,
    )
    tracker = CentroidTracker(
        max_disappeared=config.TRACKER_MAX_DISAPPEARED,
        max_distance=config.TRACKER_MAX_DISTANCE,
    )

    # Metal sensörü tetiklendiğinde kamerayı baskılama zamanlayıcısı (thread-safe)
    state_lock = threading.Lock()
    metal_state = {"suppress_until": 0.0}
    firebase_ref = {"bridge": None}

    def handle_nodemcu_metal(event_id: int, a0_val: int):
        """NodeMCU A0 > 500 metal bildirdiğinde kamerayı 2 sn baskılar ve Metal sayacını artırır."""
        with state_lock:
            metal_state["suppress_until"] = time.time() + config.METAL_CAMERA_SUPPRESS_SEC

        # Firebase ve yerel JSON'a Metal kaydını ekle
        if firebase_ref["bridge"] is not None:
            firebase_ref["bridge"].record_detection("metal")

        json_logger.add_detection(
            object_id=100000 + int(event_id),
            category="metal",
            confidence=1.0,
            bbox=(0, 0, 0, 0),
        )
        print(
            f"[METAL ONCELIGI] Kamera {config.METAL_CAMERA_SUPPRESS_SEC:.1f} sn baskilandi "
            f"-> Metal sayaci +1 artirildi."
        )

    # 1. Çift yönlü NodeMCU Wi-Fi İstemcisi + Metal Dinleyicisi
    nodemcu_client = NodeMCUWiFiClient(
        host=args.nodemcu_ip,
        on_metal_detected=handle_nodemcu_metal,
    )

    # 2. Çift yönlü Firebase Realtime Database Köprüsü (Mobil/Web komutlarını NodeMCU'ya iletir)
    firebase_bridge = FirebaseBridge(
        on_motor_command=nodemcu_client.set_motor_speed,
        on_reset_command=nodemcu_client.reset_bins,
        on_initial_sync=nodemcu_client.sync_bins,
    )
    firebase_ref["bridge"] = firebase_bridge

    # 3. OBS Sanal Kamera
    camera = OBSCamera(
        camera_index=args.camera,
        width=config.FRAME_WIDTH,
        height=config.FRAME_HEIGHT,
        fps=config.CAMERA_FPS,
    ).open()

    prev_time = time.time()
    print("[SISTEM] Hazir! Ilk ~1 sn bandi bos tutun. Kısayollar: [B] Kalibre | [M] Maske | [Q] Cikis")

    try:
        while True:
            ret, frame = camera.read()
            if not ret or frame is None:
                print("[UYARI] OBS kameradan kare alinamadi, tekrar deneniyor...")
                time.sleep(0.05)
                continue

            now = time.time()
            with state_lock:
                metal_remaining = max(0.0, metal_state["suppress_until"] - now)

            if nodemcu_client.node_metal_locked and metal_remaining <= 0.0:
                metal_remaining = 0.5

            # MOG2 arka plan modelini güncellemeye devam et, fakat Metal geçişindeyse AI analizi YAPMA
            bboxes, fg_mask, roi_box = detector.detect(frame)

            if metal_remaining > 0:
                # Kadraja giren nesne metal olduğu için takipçiyi temiz tut ve sınıflandırma yapma
                tracker.reset()
                objects = tracker.objects
            else:
                objects = tracker.update(bboxes)

                for oid, obj in objects.items():
                    if obj.disappeared > 0:
                        continue

                    if (
                        obj.final_category is None
                        and obj.frames_seen >= config.MIN_FRAMES_BEFORE_CLASSIFY
                        and obj.frames_seen % config.CLASSIFY_EVERY_N_FRAMES == 0
                    ):
                        crop = classifier.extract_padded_crop(
                            frame, obj.bbox, padding_ratio=config.CROP_PADDING_RATIO
                        )
                        if crop.shape[0] >= 24 and crop.shape[1] >= 24:
                            cat, conf, _ = classifier.classify_crop(crop)
                            if cat in ("paper", "plastic"):
                                obj.add_vote(
                                    category=cat,
                                    confidence=conf,
                                    min_votes=config.MIN_VOTES_TO_DECIDE,
                                )

                    if obj.final_category in ("paper", "plastic") and not obj.saved_to_json:
                        # KURAL: ÖNCE yerel Wi-Fi ile Servoya komut iletilir, SONRA Firebase ve JSON yazılır
                        nodemcu_client.trigger_servo(obj.final_category)
                        firebase_bridge.record_detection(obj.final_category)
                        record = json_logger.add_detection(
                            object_id=oid,
                            category=obj.final_category,
                            confidence=obj.final_confidence,
                            bbox=obj.bbox,
                        )
                        obj.saved_to_json = True
                        if record:
                            aci_bilgi = "145°" if record["label"] == "plastic" else "110°"
                            print(
                                f"[TESPIT] ID #{record['object_id']} | {record['label'].upper()} "
                                f"(%{record['confidence'] * 100:.1f}) -> Servo {aci_bilgi} + Firebase"
                            )

            fps = 1.0 / max(now - prev_time, 1e-6)
            prev_time = now

            draw_hud(
                frame=frame,
                roi_box=roi_box,
                objects=objects,
                detector=detector,
                fps=fps,
                summary=json_logger.get_summary(),
                nodemcu_client=nodemcu_client,
                metal_remaining=metal_remaining,
            )

            cv2.imshow("Lexus Otonom Atik Ayristirma (Edge AI + Wi-Fi IoT)", frame)
            if show_mask:
                cv2.imshow("MOG2 On Plan Maskesi", fg_mask)

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            elif key == ord("b"):
                print("[SISTEM] Arka plan kalibrasyonu sifirlandi! Banti kisa sure bos birakin.")
                detector.reset_background()
                tracker.reset()
            elif key == ord("m"):
                show_mask = not show_mask
                if not show_mask:
                    try:
                        cv2.destroyWindow("MOG2 On Plan Maskesi")
                    except cv2.error:
                        pass

    except KeyboardInterrupt:
        print("\n[SISTEM] Kullanici tarafindan durduruldu.")
    finally:
        camera.release()
        nodemcu_client.close()
        firebase_bridge.close()
        json_logger.close()
        cv2.destroyAllWindows()
        s = json_logger.get_summary()
        print(
            f"[OZET] Toplam: {s['total']} | Plastik: {s['plastic']} | "
            f"Kagit: {s['paper']} | Metal: {s['metal']}"
        )


if __name__ == "__main__":
    main()
