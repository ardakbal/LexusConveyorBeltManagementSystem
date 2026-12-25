"""
Hugging Face TrashNet Sınıflandırıcı Modülü (SADECE PAPER / PLASTIC Kısıtlı)
Model: ahmzakif/TrashNet-Classification -> model/mobnet_model_quantized.tflite
- Sadece 'paper' ve 'plastic' sınıfları arasında normalize edilmiş ikili karar verir.
- En-boy oranını koruyan kare pad (letterbox) kullanarak plastik şişelerin şeklini bozmaz.
- Şeffaf plastik şişelerdeki glass/plastic karışımını telafi eder ve cardboard kaynaklı
  yanlış paper tespitlerini engeller.
"""

import glob
import os
import warnings

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
warnings.filterwarnings("ignore", category=UserWarning, module="tensorflow.lite")

import cv2
import numpy as np
import tensorflow as tf
from huggingface_hub import snapshot_download

import config


def _get_tflite_model_path(repo_id: str) -> str:
    """Hugging Face reposundan model/mobnet_model_quantized.tflite yolunu döner."""
    clean_repo_id = repo_id.replace("hf://", "").strip()

    try:
        folder_path = snapshot_download(repo_id=clean_repo_id, local_files_only=True)
        tflite_files = glob.glob(os.path.join(folder_path, "**", "*.tflite"), recursive=True)
        if tflite_files:
            return tflite_files[0]
    except Exception:
        pass

    print(f"[MODEL] Hugging Face'den TFLite modeli indiriliyor (token=False): {clean_repo_id} ...")
    folder_path = snapshot_download(
        repo_id=clean_repo_id,
        allow_patterns=["*.tflite", "**/*.tflite"],
        token=False,
    )

    tflite_files = glob.glob(os.path.join(folder_path, "**", "*.tflite"), recursive=True)
    if not tflite_files:
        raise FileNotFoundError(f"'{folder_path}' icinde .tflite model dosyasi bulunamadi.")
    return tflite_files[0]


class TrashNetClassifier:
    """Sadece PAPER ve PLASTIC sınıflarına kısıtlanmış MobileNetV2 TFLite sınıflandırıcı."""

    def __init__(self, repo_id=config.HF_REPO_ID):
        model_path = _get_tflite_model_path(repo_id)
        print(f"[MODEL] TFLite modeli yukleniyor: {os.path.basename(model_path)}")

        self.interpreter = tf.lite.Interpreter(model_path=model_path, num_threads=4)
        self.interpreter.allocate_tensors()

        self.input_details = self.interpreter.get_input_details()[0]
        self.output_details = self.interpreter.get_output_details()[0]

        in_shape = self.input_details["shape"]
        self.input_size = (int(in_shape[2]), int(in_shape[1]))  # (W, H)
        self.input_dtype = self.input_details["dtype"]
        self.class_names = list(config.TRASHNET_CLASSES)

        self.idx_paper = self.class_names.index("paper")
        self.idx_plastic = self.class_names.index("plastic")
        self.idx_glass = self.class_names.index("glass")

        print(
            f"[MODEL] Hazir! (Sadece PAPER / PLASTIC modu) | "
            f"Giris: {tuple(int(x) for x in in_shape)} ({self.input_dtype.__name__})"
        )

        # Sıcak başlatma (warm-up)
        dummy = np.zeros(in_shape, dtype=self.input_dtype)
        self.interpreter.set_tensor(self.input_details["index"], dummy)
        self.interpreter.invoke()

    @staticmethod
    def _letterbox_square(rgb: np.ndarray) -> np.ndarray:
        """En-boy oranını bozmadan görüntüyü kare yapar (plastik şişe formunu korur)."""
        h, w = rgb.shape[:2]
        if h == w:
            return rgb
        side = max(h, w)
        top = (side - h) // 2
        bottom = side - h - top
        left = (side - w) // 2
        right = side - w - left
        return cv2.copyMakeBorder(
            rgb, top, bottom, left, right, borderType=cv2.BORDER_REPLICATE
        )

    def _preprocess(self, crop_bgr: np.ndarray) -> np.ndarray:
        """BGR -> RGB -> Kare Letterbox -> 224x224 -> float32 [0, 1]."""
        rgb = cv2.cvtColor(crop_bgr, cv2.COLOR_BGR2RGB)
        squared = self._letterbox_square(rgb)
        resized = cv2.resize(squared, self.input_size, interpolation=cv2.INTER_AREA)
        arr = resized.astype(np.float32) / 255.0
        return np.expand_dims(arr, axis=0).astype(self.input_dtype)

    def classify_crop(self, crop_bgr: np.ndarray):
        """
        Verilen BGR kırpmayı SADECE 'paper' veya 'plastic' olarak sınıflandırır.
        Yeterli sinyal yoksa (gürültü / belirsiz kare) (None, 0.0, probs) döner.
        """
        if crop_bgr is None or crop_bgr.size == 0:
            return None, 0.0, {}

        tensor = self._preprocess(crop_bgr)
        self.interpreter.set_tensor(self.input_details["index"], tensor)
        self.interpreter.invoke()
        preds = self.interpreter.get_tensor(self.output_details["index"])[0]

        if np.min(preds) < 0.0 or not np.isclose(np.sum(preds), 1.0, atol=1e-2):
            exp_p = np.exp(preds - np.max(preds))
            probs = exp_p / np.sum(exp_p)
        else:
            probs = preds

        # Sadece paper ve plastic (+ şeffaf plastik için glass payı) skorlarını al
        raw_paper = float(probs[self.idx_paper])
        raw_plastic = float(probs[self.idx_plastic]) + (
            config.GLASS_TO_PLASTIC_WEIGHT * float(probs[self.idx_glass])
        )

        signal_sum = raw_paper + raw_plastic
        if signal_sum < config.MIN_SIGNAL_SUM:
            return None, 0.0, {"paper": 0.0, "plastic": 0.0}

        # İki sınıf arasında yeniden normalize et (toplam = 1.0)
        p_paper = raw_paper / signal_sum
        p_plastic = raw_plastic / signal_sum
        binary_probs = {"paper": p_paper, "plastic": p_plastic}

        if p_plastic >= p_paper and p_plastic >= config.BINARY_CONFIDENCE_THRESHOLD:
            return "plastic", p_plastic, binary_probs
        if p_paper > p_plastic and p_paper >= config.BINARY_CONFIDENCE_THRESHOLD:
            return "paper", p_paper, binary_probs

        return None, max(p_paper, p_plastic), binary_probs

    @staticmethod
    def extract_padded_crop(frame: np.ndarray, bbox, padding_ratio: float = 0.15) -> np.ndarray:
        """Bounding box etrafına oransal pay ekleyerek cisim kırpmasını güvenli şekilde alır."""
        h_img, w_img = frame.shape[:2]
        x, y, w, h = bbox
        pad_x = int(w * padding_ratio)
        pad_y = int(h * padding_ratio)

        x1 = max(0, x - pad_x)
        y1 = max(0, y - pad_y)
        x2 = min(w_img, x + w + pad_x)
        y2 = min(h_img, y + h + pad_y)

        return frame[y1:y2, x1:x2]
