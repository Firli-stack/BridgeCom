"""
train_siformer_25.py — Ekstraksi paralel (12-core) & Training LSTM Siformer (25 Kosakata)
100% kompatibel dengan _normalize_siformer_style() di Backend/gesture.py:
- Input shape : (30, 108) float32  [24 pose + 42 left hand + 42 right hand]
- Output      : 25 kelas Softmax
- Export      : TFLite (Dynamic Range Quantization: bobot INT8, I/O tetap float32)
"""
import json
import os
import re
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import cv2
import numpy as np

BASE_DIR = Path(__file__).resolve().parent
DATASET_DIR = BASE_DIR / "dataset"
MODELS_DIR = BASE_DIR / "mp_models"
HAND_MODEL = MODELS_DIR / "hand_landmarker.task"
POSE_MODEL = MODELS_DIR / "pose_landmarker.task"
CACHE_PATH = BASE_DIR / "wl_bisindo_siformer_25_cache.npz"

OUT_MODEL_KERAS = BASE_DIR / "best_bisindo_25.keras"
OUT_TFLITE = BASE_DIR / "bisindo_gesture_siformer_25.tflite"
OUT_LABELS = BASE_DIR / "bisindo_labels_25.json"
OUT_REPORT = BASE_DIR / "training_report_25.txt"

SEQ_LEN = 30
FEAT_DIM = 108
AI_INPUT_SIZE = (320, 240)
MAX_PROBE_FRAMES = 35
NUM_WORKERS = max(1, min(8, (os.cpu_count() or 4) - 2))

LABEL_MAP = {
    0: "Air",        1: "Belajar",    2: "Maaf",      3: "Makan",     4: "Saya",
    5: "Terima kasih", 6: "Apa",      7: "Teman",     8: "Rumah",     9: "Pagi",
    10: "Cari",      11: "Hari",      12: "Ingat",    13: "Lagi",     14: "Tuli",
    15: "Siapa",     16: "Kapan",     17: "Di mana",  18: "Mengapa",  19: "Bagaimana",
    20: "Dengar",    21: "Berangkat", 22: "Datang",   23: "Siang",    24: "Malam",
}
NUM_CLASSES = len(LABEL_MAP)

# ── Worker globals (di-init sekali per proses) ────────────────────────────────
_hand_lm = None
_pose_lm = None
_mp = None


def _init_worker():
    global _hand_lm, _pose_lm, _mp
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    _mp = mp
    hand_opts = vision.HandLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(HAND_MODEL)),
        num_hands=2,
        min_hand_detection_confidence=0.5,
        min_tracking_confidence=0.5,
    )
    pose_opts = vision.PoseLandmarkerOptions(
        base_options=mp_python.BaseOptions(model_asset_path=str(POSE_MODEL)),
        min_pose_detection_confidence=0.5,
    )
    _hand_lm = vision.HandLandmarker.create_from_options(hand_opts)
    _pose_lm = vision.PoseLandmarker.create_from_options(pose_opts)


def _normalize_siformer_style(pose_result, hand_result) -> np.ndarray:
    """Identik 100% dengan _normalize_siformer_style() di Backend/gesture.py."""
    body_features = np.zeros(24, dtype=np.float32)
    l_hand_features = np.zeros(42, dtype=np.float32)
    r_hand_features = np.zeros(42, dtype=np.float32)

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
                nx = (x - start_x) / (end_x - start_x) if end_x != start_x else 0.0
                ny = (y - end_y) / (start_y - end_y) if start_y != end_y else 0.0
                norm_body.extend([nx, ny])
            body_features = np.array(norm_body, dtype=np.float32)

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
            nx = (lm.x - start_x) / (end_x - start_x) if end_x != start_x else 0.0
            ny = (lm.y - start_y) / (end_y - start_y) if end_y != start_y else 0.0
            norm_hand.extend([nx, ny])
        return np.array(norm_hand, dtype=np.float32)

    if hand_result and hand_result.hand_landmarks:
        for i, hand_lms in enumerate(hand_result.hand_landmarks):
            if i < len(hand_result.handedness):
                label = hand_result.handedness[i][0].category_name
                if label == "Left":
                    l_hand_features = normalize_hand(hand_lms)
                else:
                    r_hand_features = normalize_hand(hand_lms)

    return np.concatenate([body_features, l_hand_features, r_hand_features]).astype(np.float32)


def _process_one_video(args):
    video_path, target_label, signer_id = args
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        return None

    frames = []
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        frames.append(frame)
    cap.release()

    if not frames:
        return None

    n_probe = min(len(frames), MAX_PROBE_FRAMES)
    sample_idx = np.linspace(0, len(frames) - 1, n_probe, dtype=int)

    kps = []
    for fi in sample_idx:
        small = cv2.resize(frames[fi], AI_INPUT_SIZE, interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        mp_image = _mp.Image(image_format=_mp.ImageFormat.SRGB, data=rgb)
        pose_res = _pose_lm.detect(mp_image)
        hand_res = _hand_lm.detect(mp_image)
        if hand_res and hand_res.hand_landmarks:
            kps.append(_normalize_siformer_style(pose_res, hand_res))

    if not kps:
        return None

    if len(kps) >= SEQ_LEN:
        idx = np.linspace(0, len(kps) - 1, SEQ_LEN, dtype=int)
        seq = np.array([kps[i] for i in idx], dtype=np.float32)
    else:
        pad = np.zeros((SEQ_LEN - len(kps), FEAT_DIM), dtype=np.float32)
        seq = np.vstack([np.array(kps, dtype=np.float32), pad])

    return seq, target_label, signer_id


def extract_dataset():
    t0 = time.time()
    all_videos = sorted(DATASET_DIR.glob("*.mp4"))
    tasks = []
    for vp in all_videos:
        m_lbl = re.search(r"label(\d+)", vp.name)
        m_sig = re.search(r"signer(\d+)", vp.name)
        if not m_lbl:
            continue
        raw_lbl = int(m_lbl.group(1))
        if raw_lbl not in LABEL_MAP:
            continue
        signer_id = int(m_sig.group(1)) if m_sig else -1
        tasks.append((str(vp), raw_lbl, signer_id))

    print(f"[EXTRACT] Total file ditemukan: {len(all_videos)} | Target 25 kelas: {len(tasks)}", flush=True)
    print(f"[EXTRACT] Menjalankan {NUM_WORKERS} worker paralel (max {MAX_PROBE_FRAMES} frame/video)...", flush=True)

    X_list, y_list, s_list = [], [], []
    done = 0
    with ProcessPoolExecutor(max_workers=NUM_WORKERS, initializer=_init_worker) as pool:
        futures = [pool.submit(_process_one_video, t) for t in tasks]
        for fut in as_completed(futures):
            done += 1
            res = fut.result()
            if res is not None:
                seq, lbl, sid = res
                if seq.shape == (SEQ_LEN, FEAT_DIM):
                    X_list.append(seq)
                    y_list.append(lbl)
                    s_list.append(sid)
            if done % 100 == 0 or done == len(tasks):
                elapsed = time.time() - t0
                print(f"  Progress: {done}/{len(tasks)} | Valid: {len(X_list)} | {elapsed:.1f}s", flush=True)

    X = np.array(X_list, dtype=np.float32)
    y = np.array(y_list, dtype=np.int32)
    signers = np.array(s_list, dtype=np.int32)

    assert len(X) > 0, "Total data valid = 0!"
    np.savez_compressed(CACHE_PATH, X=X, y=y, signers=signers)
    print(f"[EXTRACT] SELESAI dalam {time.time() - t0:.1f}s -> {CACHE_PATH.name} | X={X.shape}, kelas={len(np.unique(y))}/{NUM_CLASSES}", flush=True)
    return X, y, signers


def train_and_export(X, y, signers):
    import tensorflow as tf
    from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
    from sklearn.model_selection import train_test_split
    from tensorflow.keras import callbacks, layers, models, optimizers

    tf.random.set_seed(42)
    np.random.seed(42)

    unique_signers = np.unique(signers[signers >= 0])
    print(f"\n[SPLIT] Signer unik: {unique_signers.tolist()}", flush=True)

    if len(unique_signers) >= 3:
        # Signer-independent split sesuai NFR-02 Proposal
        sig_train, sig_temp = train_test_split(unique_signers, test_size=0.30, random_state=42)
        sig_val, sig_test = train_test_split(sig_temp, test_size=0.50, random_state=42)

        X_train, y_train = X[np.isin(signers, sig_train)], y[np.isin(signers, sig_train)]
        X_val, y_val = X[np.isin(signers, sig_val)], y[np.isin(signers, sig_val)]
        X_test, y_test = X[np.isin(signers, sig_test)], y[np.isin(signers, sig_test)]
        split_info = f"Signer-independent | Train: {sig_train.tolist()}, Val: {sig_val.tolist()}, Test: {sig_test.tolist()}"
    else:
        X_train, X_temp, y_train, y_temp = train_test_split(X, y, test_size=0.30, random_state=42, stratify=y)
        X_val, X_test, y_val, y_test = train_test_split(X_temp, y_temp, test_size=0.50, random_state=42, stratify=y_temp)
        split_info = "Stratified random split"

    print(f"[SPLIT] {split_info}", flush=True)
    print(f"[SPLIT] Train: {X_train.shape} | Val: {X_val.shape} | Test: {X_test.shape}", flush=True)

    y_train_oh = tf.keras.utils.to_categorical(y_train, NUM_CLASSES)
    y_val_oh = tf.keras.utils.to_categorical(y_val, NUM_CLASSES)

    model = models.Sequential([
        layers.Input(shape=(SEQ_LEN, FEAT_DIM)),
        layers.LSTM(128, return_sequences=True),
        layers.Dropout(0.3),
        layers.LSTM(64, return_sequences=False),
        layers.Dropout(0.3),
        layers.Dense(128, activation="relu"),
        layers.Dropout(0.2),
        layers.Dense(NUM_CLASSES, activation="softmax"),
    ])

    model.compile(
        optimizer=optimizers.Adam(learning_rate=1e-3),
        loss="categorical_crossentropy",
        metrics=["accuracy"],
    )

    cb = [
        callbacks.EarlyStopping(monitor="val_accuracy", patience=20, restore_best_weights=True),
        callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=7, min_lr=1e-5),
        callbacks.ModelCheckpoint(str(OUT_MODEL_KERAS), monitor="val_accuracy", save_best_only=True),
    ]

    t1 = time.time()
    print("\n[TRAIN] Memulai training LSTM 25 kelas...", flush=True)
    history = model.fit(
        X_train, y_train_oh,
        validation_data=(X_val, y_val_oh),
        epochs=100,
        batch_size=32,
        callbacks=cb,
        verbose=2,
    )
    print(f"[TRAIN] Selesai dalam {time.time() - t1:.1f}s | Best val_acc: {max(history.history['val_accuracy']):.4f}", flush=True)

    # Evaluasi pada Test Set (25 kelas, fix bug labels=range(25))
    probs = model.predict(X_test, verbose=0)
    y_pred = np.argmax(probs, axis=1)
    acc = accuracy_score(y_test, y_pred)
    all_labels = list(range(NUM_CLASSES))
    target_names = [LABEL_MAP[i] for i in all_labels]
    report_str = classification_report(
        y_test, y_pred,
        labels=all_labels,
        target_names=target_names,
        zero_division=0,
    )
    cm = confusion_matrix(y_test, y_pred, labels=all_labels)

    print(f"\n=== HASIL EVALUASI TEST SET (25 KELAS) ===", flush=True)
    print(f"Split    : {split_info}", flush=True)
    print(f"Accuracy : {acc * 100:.2f}%", flush=True)
    print(report_str, flush=True)

    # Export TFLite (Dynamic Range Quantization: bobot INT8, I/O float32)
    print("[EXPORT] Mengonversi ke TFLite (INT8 dynamic range weights, float32 I/O)...", flush=True)
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.target_spec.supported_ops = [
        tf.lite.OpsSet.TFLITE_BUILTINS,
        tf.lite.OpsSet.SELECT_TF_OPS,
    ]
    converter._experimental_lower_tensor_list_ops = False
    tflite_bytes = converter.convert()
    OUT_TFLITE.write_bytes(tflite_bytes)

    with open(OUT_LABELS, "w", encoding="utf-8") as f:
        json.dump({str(k): v for k, v in LABEL_MAP.items()}, f, indent=2, ensure_ascii=False)

    # Verifikasi load & 1x inferensi TFLite
    interpreter = tf.lite.Interpreter(model_path=str(OUT_TFLITE))
    interpreter.allocate_tensors()
    in_d = interpreter.get_input_details()
    out_d = interpreter.get_output_details()
    interpreter.set_tensor(in_d[0]["index"], X_test[0:1].astype(np.float32))
    interpreter.invoke()
    out_probs = interpreter.get_tensor(out_d[0]["index"])[0]
    pred_check = int(np.argmax(out_probs))

    summary = (
        f"BridgeCom 25-Word Siformer LSTM Report\n"
        f"======================================\n"
        f"Dataset shape  : X={X.shape}, y={y.shape}\n"
        f"Split          : {split_info}\n"
        f"Train/Val/Test : {len(X_train)}/{len(X_val)}/{len(X_test)}\n"
        f"Best val_acc   : {max(history.history['val_accuracy']) * 100:.2f}%\n"
        f"Test Accuracy  : {acc * 100:.2f}%\n"
        f"TFLite file    : {OUT_TFLITE.name} ({len(tflite_bytes)/1024:.1f} KB)\n"
        f"TFLite input   : shape={in_d[0]['shape'].tolist()} dtype={in_d[0]['dtype']}\n"
        f"TFLite output  : shape={out_d[0]['shape'].tolist()} dtype={out_d[0]['dtype']}\n"
        f"Verify sample0 : pred={pred_check} ({LABEL_MAP[pred_check]}) conf={out_probs[pred_check]:.4f}, true={y_test[0]} ({LABEL_MAP[int(y_test[0])]})\n"
        f"\n{report_str}\n"
        f"Confusion Matrix shape: {cm.shape}\n"
    )
    OUT_REPORT.write_text(summary, encoding="utf-8")
    print(f"\n[OK] Export & verifikasi selesai!\n  - {OUT_TFLITE} ({len(tflite_bytes)/1024:.1f} KB)\n  - {OUT_LABELS}\n  - {OUT_REPORT}", flush=True)


if __name__ == "__main__":
    if CACHE_PATH.exists():
        print(f"[CACHE] Memuat cache lokal: {CACHE_PATH.name}", flush=True)
        d = np.load(CACHE_PATH)
        X, y, signers = d["X"], d["y"], d["signers"]
    else:
        X, y, signers = extract_dataset()
    train_and_export(X, y, signers)
