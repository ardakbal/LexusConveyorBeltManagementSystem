"""
LexusConveyorBeltManagementSystem - Merkezi Yapay Zeka ve IoT Yapılandırması
OBS Sanal Kamera, OpenCV MOG2, TrashNet (Paper/Plastic), Çift Yönlü NodeMCU Wi-Fi REST
ve Yeni Firebase Realtime Database (otonomatikayristirma) ayarları.
"""

import os

# =========================================================
# 1. OBS SANAL KAMERA AYARLARI
# =========================================================
CAMERA_INDEX = 1
FRAME_WIDTH = 640
FRAME_HEIGHT = 480
CAMERA_FPS = 30

# =========================================================
# 2. KONVEYÖR BANT ROI (İLGİ ALANI) VE ALGILAMA AYARLARI
# =========================================================
ROI_X1_RATIO = 0.10
ROI_Y1_RATIO = 0.10
ROI_X2_RATIO = 0.90
ROI_Y2_RATIO = 0.90

MOG2_HISTORY = 300
MOG2_VAR_THRESHOLD = 45
MOG2_LEARNING_RATE = 0.001
BG_CALIBRATION_FRAMES = 35

MIN_CONTOUR_AREA = 4000
MAX_CONTOUR_AREA = 180000
CROP_PADDING_RATIO = 0.15

# =========================================================
# 3. NESNE TAKİP (ID ATAMA) VE OYLAMA AYARLARI
# =========================================================
TRACKER_MAX_DISAPPEARED = 20
TRACKER_MAX_DISTANCE = 110
MIN_FRAMES_BEFORE_CLASSIFY = 3
CLASSIFY_EVERY_N_FRAMES = 3
MIN_VOTES_TO_DECIDE = 5

# =========================================================
# 4. HUGGING FACE TRASHNET (SADECE PAPER & PLASTIC)
# =========================================================
HF_REPO_ID = "ahmzakif/TrashNet-Classification"
DEFAULT_INPUT_SIZE = (224, 224)

TRASHNET_CLASSES = [
    "cardboard",
    "glass",
    "metal",
    "paper",
    "plastic",
    "trash",
]

GLASS_TO_PLASTIC_WEIGHT = 0.65
MIN_SIGNAL_SUM = 0.15
BINARY_CONFIDENCE_THRESHOLD = 0.58

# =========================================================
# 5. YEREL JSON ÇIKTI DOSYASI
# =========================================================
OUTPUT_JSON_PATH = os.path.join(os.path.dirname(__file__), "detections.json")

# =========================================================
# 6. YENİ FIREBASE REALTIME DATABASE AYARLARI
# =========================================================
FIREBASE_RTDB_URL = "https://otonomatikayristirma-default-rtdb.firebaseio.com"
FIREBASE_ENABLED = True
FIREBASE_POLL_INTERVAL = 1.0     # Mobil/Web kontrol komutlarını okuma periyodu (sn)
DEFAULT_MOTOR_SPEED = 200        # bant_calisiyor=true olduğunda varsayılan L298N PWM hızı (100-255)

# =========================================================
# 7. ÇİFT YÖNLÜ NODEMCU WI-FI (HTTP REST) AYARLARI
# =========================================================
NODEMCU_WIFI_ENABLED = True
NODEMCU_HOST = os.getenv("NODEMCU_HOST", "konveyor.local")
NODEMCU_PORT = 80
NODEMCU_TIMEOUT = 1.2
NODEMCU_POLL_INTERVAL = 0.5      # NodeMCU durum & yedek metal kontrol periyodu (sn)

# NodeMCU'dan anında "METAL" bildirimi alacak yerel Python HTTP dinleyici portu
PYTHON_LISTENER_PORT = 5050
METAL_CAMERA_SUPPRESS_SEC = 2.0  # Metal bildiriminde kameranın AI analizini durdurma süresi (sn)
