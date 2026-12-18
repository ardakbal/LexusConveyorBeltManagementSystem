"""
OBS Sanal Kamera (Virtual Camera) Bağlantı ve Test Modülü
Windows'ta DirectShow (CAP_DSHOW) kullanarak OBS Virtual Camera akışını düşük gecikmeyle açar.
Doğrudan çalıştırıldığında kamera indekslerini test eder ve önizleme penceresi açar:
    python Webcam/webcam.py
"""

import os
import sys
import time
import cv2


class OBSCamera:
    """OBS Sanal Kamera yöneticisi."""

    def __init__(self, camera_index=1, width=640, height=480, fps=30):
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.fps = fps
        self.cap = None

    @staticmethod
    def _backend():
        return cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY

    def open(self):
        """OBS Sanal Kamerayı açar ve çözünürlük ayarlarını uygular."""
        backend = self._backend()
        self.cap = cv2.VideoCapture(self.camera_index, backend)

        if not self.cap.isOpened():
            # DirectShow başarısız olursa varsayılan backend ile tekrar dene
            self.cap = cv2.VideoCapture(self.camera_index)

        if not self.cap.isOpened():
            raise RuntimeError(
                f"Kamera indeksi {self.camera_index} acilamadi! "
                "OBS Studio'da 'Sanal Kamerayi Baslat' (Start Virtual Camera) aktif mi kontrol edin "
                "veya config.py icindeki CAMERA_INDEX degerini (0, 1, 2) degistirin."
            )

        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self.cap.set(cv2.CAP_PROP_FPS, self.fps)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        print(f"[KAMERA] Indeks {self.camera_index} acildi ({actual_w}x{actual_h}).")
        return self

    def read(self):
        """Kameradan bir kare okur."""
        if self.cap is None or not self.cap.isOpened():
            return False, None
        return self.cap.read()

    def release(self):
        """Kamera kaynağını serbest bırakır."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
            print("[KAMERA] Kapatildi.")

    @staticmethod
    def list_available_cameras(max_index=5):
        """Sistemde erişilebilen kamera indekslerini listeler."""
        available = []
        backend = OBSCamera._backend()
        for idx in range(max_index):
            cap = cv2.VideoCapture(idx, backend)
            if cap.isOpened():
                ret, frame = cap.read()
                if ret and frame is not None:
                    h, w = frame.shape[:2]
                    available.append((idx, w, h))
                cap.release()
        return available


def main():
    print("[TEST] Kullanilabilir kameralar taraniyor...")
    cams = OBSCamera.list_available_cameras(max_index=5)
    if not cams:
        print("[HATA] Hicbir kamera bulunamadi. OBS Sanal Kamera acik mi?")
        sys.exit(1)

    for idx, w, h in cams:
        print(f"  -> Kamera Indeksi {idx}: {w}x{h}")

    chosen_idx = int(sys.argv[1]) if len(sys.argv) > 1 else cams[-1][0]
    print(f"[TEST] Kamera {chosen_idx} aciliyor... Cikmak icin 'q' tusuna basin.")

    cam = OBSCamera(camera_index=chosen_idx).open()
    prev_time = time.time()

    try:
        while True:
            ret, frame = cam.read()
            if not ret or frame is None:
                print("[UYARI] Kare okunamadi.")
                time.sleep(0.05)
                continue

            now = time.time()
            fps = 1.0 / max(now - prev_time, 1e-6)
            prev_time = now

            cv2.putText(
                frame,
                f"OBS Kamera Test | Indeks: {chosen_idx} | FPS: {fps:.1f}",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                (0, 255, 0),
                2,
            )
            cv2.imshow("OBS Sanal Kamera Test", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cam.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
