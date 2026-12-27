"""
gesture.py — Deteksi gestur BISINDO dengan MediaPipe & TFLite
Dioptimalkan untuk Raspberry Pi 4:
- Komputasi MediaPipe menggunakan salinan citra 320x240 (hemat CPU 3-4x, koordinat tetap ter-normalisasi).
- Thread-safe state locking tanpa race condition.
- Buffer hanya menyimpan frame landmark unik saat tangan terdeteksi (tanpa duplikat).
- Anti-spam: buffer flush + cooldown state + consume-once detection event.
"""
import json
import os
import threading
import time
import urllib.request
from pathlib import Path

import cv2
import mediapipe as mp
from mediapipe.tasks import python as mp_python
from mediapipe.tasks.python import vision
import numpy as np

BASE_DIR = Path(__file__).resolve().parent

# ── Load Model TFLite & Labels ─────────────────────────────────────────────
MODEL_FILE = BASE_DIR / "bisindo_gesture_siformer.tflite"
LABELS_FILE = BASE_DIR / "bisindo_labels.json"

try:
    import tensorflow as tf

    interpreter = tf.lite.Interpreter(model_path=str(MODEL_FILE))
    interpreter.allocate_tensors()

    input_details = interpreter.get_input_details()
    output_details = interpreter.get_output_details()

    with open(LABELS_FILE, "r", encoding="utf-8") as f:
        LABEL_MAP = json.load(f)

    MODEL_LOADED = True
    print("[gesture] [OK] TFLite model loaded successfully!")
except Exception as e:
    interpreter = None
    input_details = None
    output_details = None
    MODEL_LOADED = False
    print(f"[gesture] [INFO] Model TFLite tidak aktif ({e}), mode fallback deteksi dasar.")
    LABEL_MAP = {}


# ── MediaPipe Setup (Pose + Hand Landmarker) ───────────────────────────────
MODELS_DIR = BASE_DIR / "mp_models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

HAND_MODEL_PATH = MODELS_DIR / "hand_landmarker.task"
POSE_MODEL_PATH = MODELS_DIR / "pose_landmarker.task"

if not HAND_MODEL_PATH.exists():
    print("[gesture] Downloading Hand Landmarker model...")
    urllib.request.urlretrieve(
        "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task",
        str(HAND_MODEL_PATH),
    )

if not POSE_MODEL_PATH.exists():
    print("[gesture] Downloading Pose Landmarker model...")
    urllib.request.urlretrieve(
        "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
        str(POSE_MODEL_PATH),
    )

hand_options = vision.HandLandmarkerOptions(
    base_options=mp_python.BaseOptions(model_asset_path=str(HAND_MODEL_PATH)),
    num_hands=2,
    min_hand_detection_confidence=0.5,
    min_tracking_confidence=0.5,
)

pose_options = vision.PoseLandmarkerOptions(
    base_options=mp_python.BaseOptions(model_asset_path=str(POSE_MODEL_PATH)),
    min_pose_detection_confidence=0.5,
)

SEQ_LEN = 30
CONF_THRESHOLD = float(os.getenv("CONF_THRESHOLD", "0.60"))
COOLDOWN_SECONDS = float(os.getenv("GESTURE_COOLDOWN_SECONDS", "1.0"))
INFER_FRAME_SKIP = max(1, int(os.getenv("MP_FRAME_SKIP", "2")))
AI_INPUT_SIZE = (320, 240)
OVERLAY_DISPLAY_SECONDS = 2.5

HAND_CONNECTIONS = [
    (0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12), (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20), (0, 17),
]

POSE_CONNECTIONS = [
    (11, 12), (11, 13), (13, 15), (12, 14), (14, 16), (11, 23), (12, 24), (23, 24),
]


class _State:
    def __init__(self):
        self.lock = threading.Lock()
        self.buffer = []
        self.no_hand_streak = 0
        self.pending_event = None  # Consume-once event: {"gloss", "confidence", "ts", "seq"}
        self.low_confidence_flag = False
        self.detection_seq = 0
        self.cooldown_until = 0.0
        self.display_gloss = None
        self.display_conf = 0.0
        self.display_until = 0.0
        self.infer_busy = False
        self._prev_time = time.time()
        self.current_fps = 0.0
        self.hand_detected = False
        self.hand_landmarker = None
        self.pose_landmarker = None
        self.frame_count = 0
        self.last_pose_result = None
        self.last_hand_result = None


_st = _State()


def reset_detection_state():
    """Reset buffer & state deteksi saat sesi kamera dimatikan atau masuk standby."""
    with _st.lock:
        _st.buffer.clear()
        _st.no_hand_streak = 0
        _st.pending_event = None
        _st.low_confidence_flag = False
        _st.display_gloss = None
        _st.display_conf = 0.0
        _st.display_until = 0.0
        _st.hand_detected = False


def get_ai_metrics() -> dict:
    """Ambil metrik status AI secara thread-safe untuk telemetri."""
    with _st.lock:
        return {
            "model_loaded": MODEL_LOADED,
            "fps": round(float(_st.current_fps), 1),
            "hand_detected": bool(_st.hand_detected),
            "buffer_len": len(_st.buffer),
        }


def _init_landmarkers():
    if _st.hand_landmarker is None:
        _st.hand_landmarker = vision.HandLandmarker.create_from_options(hand_options)
    if _st.pose_landmarker is None:
        _st.pose_landmarker = vision.PoseLandmarker.create_from_options(pose_options)
    return _st.hand_landmarker, _st.pose_landmarker


def detect_hand_standby_probe(frame: np.ndarray) -> tuple[np.ndarray, bool]:
    """
    Mode Smart Standby (low-rate polling) sesuai FR-04 & NFR-09:
    - Hanya menjalankan hand_landmarker pada citra 320x240 (tanpa pose & tanpa TFLite).
    - Menghemat CPU dan menurunkan suhu Raspberry Pi 4 secara signifikan saat idle.
    - Begitu tangan muncul kembali, mengembalikan hand_found=True untuk wake-up < 1 detik.
    """
    hand_landmarker, _ = _init_landmarkers()

    small_bgr = cv2.resize(frame, AI_INPUT_SIZE, interpolation=cv2.INTER_LINEAR)
    rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

    hand_res = hand_landmarker.detect(mp_image)
    hand_found = bool(hand_res and hand_res.hand_landmarks)

    with _st.lock:
        _st.hand_detected = hand_found
        _st.current_fps = 2.0

    if not hand_found:
        h, w = frame.shape[:2]
        # Overlay ringan penanda mode hemat daya (hanya digambar bila masih standby)
        cv2.rectangle(frame, (12, 12), (min(w - 12, 460), 54), (30, 30, 30), -1)
        cv2.putText(
            frame,
            "SMART STANDBY - Arahkan tangan untuk aktif",
            (22, 39),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (0, 215, 255),
            2,
            cv2.LINE_AA,
        )
    return frame, hand_found


def _draw_landmarks(frame, landmarks, connections, h, w, color=(0, 220, 130)):
    for start_idx, end_idx in connections:
        if start_idx < len(landmarks) and end_idx < len(landmarks):
            start = landmarks[start_idx]
            end = landmarks[end_idx]
            start_pt = (int(start.x * w), int(start.y * h))
            end_pt = (int(end.x * w), int(end.y * h))
            cv2.line(frame, start_pt, end_pt, (200, 255, 230), 1)

    for landmark in landmarks:
        pt = (int(landmark.x * w), int(landmark.y * h))
        cv2.circle(frame, pt, 4, color, -1)


def _normalize_siformer_style(pose_result, hand_result):
    body_features = np.zeros(24)
    l_hand_features = np.zeros(42)
    r_hand_features = np.zeros(42)

    if pose_result and pose_result.pose_landmarks:
        lms = pose_result.pose_landmarks[0]
        neck_x = (lms[11].x + lms[12].x) / 2
        neck_y = (lms[11].y + lms[12].y) / 2

        head_metric = np.sqrt((lms[11].x - lms[12].x) ** 2 + (lms[11].y - lms[12].y) ** 2)
        if head_metric == 0:
            head_metric = np.sqrt((neck_x - lms[0].x) ** 2 + (neck_y - lms[0].y) ** 2)

        if head_metric > 0:
            start_x = neck_x - 3 * head_metric
            start_y = lms[2].y + head_metric
            end_x = neck_x + 3 * head_metric
            end_y = start_y - 6 * head_metric

            body_pts = [
                (lms[0].x, lms[0].y), (neck_x, neck_y), (lms[5].x, lms[5].y),
                (lms[2].x, lms[2].y), (lms[8].x, lms[8].y), (lms[7].x, lms[7].y),
                (lms[12].x, lms[12].y), (lms[11].x, lms[11].y), (lms[14].x, lms[14].y),
                (lms[13].x, lms[13].y), (lms[16].x, lms[16].y), (lms[15].x, lms[15].y),
            ]

            norm_body = []
            for x, y in body_pts:
                nx = (x - start_x) / (end_x - start_x) if end_x != start_x else 0
                ny = (y - end_y) / (start_y - end_y) if start_y != end_y else 0
                norm_body.extend([nx, ny])
            body_features = np.array(norm_body)

    def normalize_hand(hand_lms):
        xs = [lm.x for lm in hand_lms]
        ys = [lm.y for lm in hand_lms]
        width, height = max(xs) - min(xs), max(ys) - min(ys)

        if width > height:
            delta_x = 0.1 * width
            delta_y = delta_x + ((width - height) / 2)
        else:
            delta_y = 0.1 * height
            delta_x = delta_y + ((height - width) / 2)

        start_x, end_x = min(xs) - delta_x, max(xs) + delta_x
        start_y, end_y = min(ys) - delta_y, max(ys) + delta_y

        norm_hand = []
        for lm in hand_lms:
            nx = (lm.x - start_x) / (end_x - start_x) if end_x != start_x else 0
            ny = (lm.y - start_y) / (end_y - start_y) if end_y != start_y else 0
            norm_hand.extend([nx, ny])
        return np.array(norm_hand)

    if hand_result and hand_result.hand_landmarks:
        for i, hand_lms in enumerate(hand_result.hand_landmarks):
            if i < len(hand_result.handedness):
                label = hand_result.handedness[i][0].category_name
                if label == "Left":
                    l_hand_features = normalize_hand(hand_lms)
                else:
                    r_hand_features = normalize_hand(hand_lms)

    return np.concatenate([body_features, l_hand_features, r_hand_features])


def _infer(seq: np.ndarray):
    try:
        interpreter.set_tensor(input_details[0]["index"], seq[np.newaxis].astype(np.float32))
        interpreter.invoke()

        probs = interpreter.get_tensor(output_details[0]["index"])[0]
        best_idx = int(np.argmax(probs))
        best_conf = float(probs[best_idx])

        label_key = str(best_idx)
        gloss = LABEL_MAP.get(label_key, None)
        now = time.time()

        with _st.lock:
            if best_conf >= CONF_THRESHOLD and gloss:
                _st.detection_seq += 1
                _st.pending_event = {
                    "gloss": gloss,
                    "confidence": best_conf,
                    "ts": now,
                    "seq": _st.detection_seq,
                }
                _st.display_gloss = gloss
                _st.display_conf = best_conf
                _st.display_until = now + OVERLAY_DISPLAY_SECONDS
                # State transition anti-spam: flush buffer & aktifkan cooldown
                _st.buffer.clear()
                _st.cooldown_until = now + COOLDOWN_SECONDS
                _st.low_confidence_flag = False
            else:
                _st.low_confidence_flag = True
    except Exception as e:
        print(f"[gesture] Error inferensi TFLite: {e}")
    finally:
        with _st.lock:
            _st.infer_busy = False


def detect_hand(frame: np.ndarray):
    """
    Proses 1 frame kamera:
    - Salin & skalakan ke 320x240 khusus untuk komputasi MediaPipe (ringan di RPi 4).
    - Gambar landmark & status pada frame tampilan asli.
    - Kembalikan (frame, new_event_or_None, meta_dict) dengan pola consume-once.
    """
    _st.frame_count += 1
    now = time.time()

    hand_landmarker, pose_landmarker = _init_landmarkers()

    ran_detection = False
    if _st.frame_count % INFER_FRAME_SKIP == 0 or _st.last_hand_result is None:
        small_bgr = cv2.resize(frame, AI_INPUT_SIZE, interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(small_bgr, cv2.COLOR_BGR2RGB)
        mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

        pose_res = pose_landmarker.detect(mp_image)
        hand_res = hand_landmarker.detect(mp_image)

        _st.last_pose_result = pose_res
        _st.last_hand_result = hand_res
        ran_detection = True
    else:
        pose_res = _st.last_pose_result
        hand_res = _st.last_hand_result

    h, w = frame.shape[:2]

    if pose_res and pose_res.pose_landmarks:
        _draw_landmarks(frame, pose_res.pose_landmarks[0], POSE_CONNECTIONS, h, w, (0, 220, 130))

    hand_found = False
    if hand_res and hand_res.hand_landmarks:
        for hand_lms in hand_res.hand_landmarks:
            hand_found = True
            _draw_landmarks(frame, hand_lms, HAND_CONNECTIONS, h, w, (255, 200, 0))

    status_txt = "Tangan Terdeteksi" if hand_found else "Tidak Ada Tangan"
    status_color = (0, 230, 100) if hand_found else (60, 60, 200)
    cv2.putText(frame, status_txt, (16, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.65, status_color, 2, cv2.LINE_AA)

    dt = max(now - _st._prev_time, 1e-6)
    inst_fps = 1.0 / dt
    _st._prev_time = now

    with _st.lock:
        # Exponential moving average agar pembacaan FPS stabil
        _st.current_fps = inst_fps if _st.current_fps == 0 else (0.8 * _st.current_fps + 0.2 * inst_fps)
        _st.hand_detected = hand_found
        fps_display = int(_st.current_fps)

    cv2.putText(frame, f"FPS {fps_display}", (w - 110, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 220, 0), 2, cv2.LINE_AA)

    # Hanya masukkan ke buffer jika frame baru benar-benar diekstrak MediaPipe (hindari duplikat)
    if MODEL_LOADED and ran_detection:
        if hand_found:
            kp = _normalize_siformer_style(pose_res, hand_res)
            seq_to_run = None
            with _st.lock:
                _st.no_hand_streak = 0
                if now >= _st.cooldown_until:
                    _st.buffer.append(kp)
                    if len(_st.buffer) > SEQ_LEN:
                        _st.buffer.pop(0)
                    if len(_st.buffer) == SEQ_LEN and not _st.infer_busy:
                        seq_to_run = np.array(_st.buffer)
                        _st.infer_busy = True

            if seq_to_run is not None:
                threading.Thread(target=_infer, args=(seq_to_run,), daemon=True).start()
        else:
            with _st.lock:
                _st.no_hand_streak += 1
                # Bersihkan buffer jika tangan hilang cukup lama agar gestur lama tidak nyangkut
                if _st.no_hand_streak >= 8 and _st.buffer:
                    _st.buffer.clear()

    # Ambil hasil consume-once secara thread-safe
    with _st.lock:
        new_event = _st.pending_event
        _st.pending_event = None
        low_conf = _st.low_confidence_flag
        _st.low_confidence_flag = False

        if _st.display_gloss and now <= _st.display_until:
            overlay_gloss = _st.display_gloss
            overlay_conf = _st.display_conf
        else:
            overlay_gloss = None
            overlay_conf = 0.0

    if overlay_gloss:
        cv2.rectangle(frame, (12, h - 80), (min(w - 12, 400), h - 12), (0, 0, 0), -1)
        cv2.putText(frame, overlay_gloss, (20, h - 32), cv2.FONT_HERSHEY_DUPLEX, 1.3, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(frame, f"{int(overlay_conf * 100)}%", (20, h - 16), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 230, 100), 1, cv2.LINE_AA)

    meta = {
        "hand_detected": hand_found,
        "fps": fps_display,
        "low_confidence": low_conf,
    }
    return frame, new_event, meta
