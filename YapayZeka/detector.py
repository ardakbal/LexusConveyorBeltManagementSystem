"""
Konveyör Bant Renginden Bağımsız Nesne Algılayıcı (OpenCV)
Adaptif MOG2 arka plan çıkarma + gölge filtreleme + morfolojik temizlik + ROI.
Konveyör bandı siyah, beyaz, yeşil, mavi veya desenli olsa da çalışır.
"""

import cv2
import numpy as np


class ConveyorObjectDetector:
    """Bant renginden bağımsız olarak geçen cisimlerin bounding box'larını bulur."""

    def __init__(
        self,
        roi_ratios=(0.10, 0.10, 0.90, 0.90),
        history=300,
        var_threshold=40,
        learning_rate=0.001,
        calibration_frames=35,
        min_area=2500,
        max_area=180000,
    ):
        self.roi_ratios = roi_ratios
        self.history = history
        self.var_threshold = var_threshold
        self.learning_rate = learning_rate
        self.calibration_frames = calibration_frames
        self.min_area = min_area
        self.max_area = max_area

        self.bg_subtractor = None
        self.frame_count = 0
        self._kernel_open = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        self._kernel_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
        self.reset_background()

    def reset_background(self):
        """Arka plan modelini sıfırlar (bant veya ışık değiştiğinde 'b' tuşu ile çağrılır)."""
        self.bg_subtractor = cv2.createBackgroundSubtractorMOG2(
            history=self.history,
            varThreshold=self.var_threshold,
            detectShadows=True,
        )
        self.frame_count = 0

    @property
    def is_calibrated(self):
        return self.frame_count >= self.calibration_frames

    def get_roi_box(self, frame_shape):
        """Kare boyutuna göre piksel cinsinden ROI (x1, y1, x2, y2) döner."""
        h, w = frame_shape[:2]
        rx1, ry1, rx2, ry2 = self.roi_ratios
        return (
            int(w * rx1),
            int(h * ry1),
            int(w * rx2),
            int(h * ry2),
        )

    def detect(self, frame):
        """
        Verilen kareden ROI içindeki cisimlerin bounding box listesini döner.
        Dönüş: (detections, fg_mask_roi, roi_box)
            detections: [(x, y, w, h), ...]  -> tam kare koordinatlarında
        """
        x1, y1, x2, y2 = self.get_roi_box(frame.shape)
        roi = frame[y1:y2, x1:x2]

        # Hafif bulanıklaştırma: bant dokusundan ve kamera sensöründen kaynaklı gürültüyü azaltır
        blurred = cv2.GaussianBlur(roi, (5, 5), 0)

        self.frame_count += 1
        if not self.is_calibrated:
            # Kalibrasyon aşamasında boş bandı hızlı öğren
            fg_mask = self.bg_subtractor.apply(blurred, learningRate=0.1)
            return [], fg_mask, (x1, y1, x2, y2)

        # Çalışma aşamasında çok düşük öğrenme hızı: cisim bantta yavaş aksa da arka plana karışmaz
        fg_mask = self.bg_subtractor.apply(blurred, learningRate=self.learning_rate)

        # MOG2 gölgeleri gri (127) olarak işaretler; >200 eşiğiyle gölgeleri tamamen sil
        _, clean_mask = cv2.threshold(fg_mask, 200, 255, cv2.THRESH_BINARY)

        # Morfolojik temizlik: küçük noktaları sil, şeffaf plastik içindeki boşlukları kapat
        clean_mask = cv2.morphologyEx(clean_mask, cv2.MORPH_OPEN, self._kernel_open, iterations=1)
        clean_mask = cv2.morphologyEx(clean_mask, cv2.MORPH_CLOSE, self._kernel_close, iterations=2)
        clean_mask = cv2.dilate(clean_mask, self._kernel_open, iterations=1)

        contours, _ = cv2.findContours(clean_mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        raw_boxes = []
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < self.min_area or area > self.max_area:
                continue
            bx, by, bw, bh = cv2.boundingRect(cnt)
            # Tam kare koordinatlarına çevir
            raw_boxes.append((x1 + bx, y1 + by, bw, bh))

        # Birbirine çok yakın / iç içe parçalı kutuları birleştir (şeffaf şişeler için kritik)
        merged_boxes = self._merge_overlapping_boxes(raw_boxes, pad=10)
        return merged_boxes, clean_mask, (x1, y1, x2, y2)

    @staticmethod
    def _merge_overlapping_boxes(boxes, pad=10):
        """Aynı cismin parçalı konturlarını tek bir temiz bounding box'ta birleştirir."""
        if len(boxes) <= 1:
            return boxes

        rects = [[x, y, x + w, y + h] for (x, y, w, h) in boxes]
        merged = True
        while merged:
            merged = False
            new_rects = []
            used = [False] * len(rects)
            for i in range(len(rects)):
                if used[i]:
                    continue
                ax1, ay1, ax2, ay2 = rects[i]
                for j in range(i + 1, len(rects)):
                    if used[j]:
                        continue
                    bx1, by1, bx2, by2 = rects[j]
                    # pad kadar genişleterek kesişim kontrolü
                    if not (
                        ax2 + pad < bx1
                        or bx2 + pad < ax1
                        or ay2 + pad < by1
                        or by2 + pad < ay1
                    ):
                        ax1 = min(ax1, bx1)
                        ay1 = min(ay1, by1)
                        ax2 = max(ax2, bx2)
                        ay2 = max(ay2, by2)
                        used[j] = True
                        merged = True
                used[i] = True
                new_rects.append([ax1, ay1, ax2, ay2])
            rects = new_rects

        return [(r[0], r[1], r[2] - r[0], r[3] - r[1]) for r in rects]
