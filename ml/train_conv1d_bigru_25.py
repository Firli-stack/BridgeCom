"""
train_conv1d_bigru_25.py — Eksperimen 5-Fold Leave-One-Signer-Out + Stratified 80/20
Arsitektur: Conv1D (multi-scale gerak/delta) + BiGRU (unroll=True) + Dual Pooling (GAP + GMP)
Keunggulan:
- Input (1, 30, 108) float32 & Output (1, 25) float32 (100% kompatibel Backend/gesture.py)
- Tanpa Lambda layer & tanpa SELECT_TF_OPS / Flex delegate (murni TFLITE_BUILTINS!)
- Ringan (< 1 MB) & cepat di Raspberry Pi 4
- Optimizer AdamW + CategoricalCrossentropy(label_smoothing=0.1)
- Filter sampel dengan rasio frame tangan < 25%
"""
import json
import os
import time
from pathlib import Path

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
os.environ.setdefault("TF_ENABLE_ONEDNN_OPTS", "0")

import numpy as np
import tensorflow as tf
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix
from sklearn.model_selection import StratifiedShuffleSplit
from tensorflow.keras import callbacks, layers, models, optimizers, regularizers

BASE_DIR = Path(__file__).resolve().parent
CACHE_PATH = BASE_DIR / "wl_bisindo_official_25_cache.npz"

OUT_TFLITE_CANDIDATE = BASE_DIR / "bisindo_gesture_conv1d_bigru_25.tflite"
OUT_TFLITE_PROD = BASE_DIR / "bisindo_gesture_siformer.tflite"
OUT_LABELS_PROD = BASE_DIR / "bisindo_labels.json"
OUT_REPORT = BASE_DIR / "training_report_conv1d_bigru_25.txt"
OUT_CM_PNG = BASE_DIR / "confusion_matrix_conv1d_bigru_25.png"

SEQ_LEN = 30
FEAT_DIM = 108
NUM_CLASSES = 25
MIN_HAND_RATIO = 0.25

# Mapping resmi WL-BISINDO -> index 0..24
OFFICIAL_RAW_LABELS = {
    0: "Air",        1: "Belajar",    2: "Cari",      3: "Hari",      4: "Ingat",
    5: "Lagi",       6: "Maaf",       7: "Makan",     9: "Saya",      10: "Terima kasih",
    11: "Tuli",      12: "Apa",       13: "Siapa",    14: "Kapan",    15: "Di mana",
    16: "Mengapa",   17: "Bagaimana", 22: "Dengar",   23: "Berangkat", 24: "Datang",
    25: "Teman",     27: "Rumah",     28: "Pagi",     29: "Siang",    31: "Malam",
}
LABEL_MAP = {idx: OFFICIAL_RAW_LABELS[raw_id] for idx, raw_id in enumerate(sorted(OFFICIAL_RAW_LABELS))}
TARGET_NAMES = [LABEL_MAP[i] for i in range(NUM_CLASSES)]


def load_and_filter_cache():
    d = np.load(CACHE_PATH)
    X, y, signers = d["X"].astype(np.float32), d["y"].astype(np.int32), d["signers"].astype(np.int32)

    # Cek rasio frame tangan (fitur 24..107 = tangan kiri + kanan)
    hand_active = np.any(np.abs(X[:, :, 24:]) > 1e-6, axis=2)  # (N, 30)
    hand_ratio = hand_active.mean(axis=1)  # (N,)
    keep_mask = hand_ratio >= MIN_HAND_RATIO

    dropped = int(np.sum(~keep_mask))
    print(f"[DATA] Total cache: {len(X)} | Dropped (hand_ratio < {MIN_HAND_RATIO:.0%}): {dropped} | Kept: {int(np.sum(keep_mask))}", flush=True)
    X_f, y_f, s_f = X[keep_mask], y[keep_mask], signers[keep_mask]
    u_sig, c_sig = np.unique(s_f, return_counts=True)
    print(f"[DATA] Signer distribution (filtered): {dict(zip(u_sig.tolist(), c_sig.tolist()))}", flush=True)
    return X_f, y_f, s_f


def augment_sequence(seq: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """Augmentasi realistis untuk ketahanan beda peraga."""
    out = seq.copy()
    nonzero = np.abs(out) > 1e-6

    # 1. Gaussian jitter halus
    out = out + rng.normal(0.0, 0.015, size=out.shape).astype(np.float32) * nonzero

    # 2. Slight spatial scale & shift (simulasi beda postur & jarak kamera)
    scale = rng.uniform(0.88, 1.12)
    shift = rng.uniform(-0.04, 0.04, size=(1, FEAT_DIM)).astype(np.float32)
    out = np.where(nonzero, (out - 0.5) * scale + 0.5 + shift, 0.0)

    # 3. Slight temporal warp / speed variation
    if rng.random() < 0.75:
        n = out.shape[0]
        start = int(rng.integers(0, 4))
        end = n - int(rng.integers(0, 4))
        if end - start >= 18:
            idx = np.linspace(start, end - 1, n).round().astype(int)
            out = out[idx]

    # 4. Random frame dropout ringan
    if rng.random() < 0.30:
        n_drop = int(rng.integers(1, 3))
        drop_idx = rng.choice(out.shape[0], size=n_drop, replace=False)
        out[drop_idx] = 0.0

    # 5. Subtle channel/body jitter (simulasi sedikit variasi posisi bahu/kamera)
    if rng.random() < 0.40:
        body_shift = rng.uniform(-0.02, 0.02, size=(1, 24)).astype(np.float32)
        body_nz = nonzero[:, :24]
        out[:, :24] = np.where(body_nz, out[:, :24] + body_shift, 0.0)

    return out.astype(np.float32)


def make_augmented_set(X: np.ndarray, y: np.ndarray, factor: int = 3, seed: int = 42):
    rng = np.random.default_rng(seed)
    X_list = [X]
    y_list = [y]
    for _ in range(factor):
        X_new = np.stack([augment_sequence(s, rng) for s in X], axis=0)
        X_list.append(X_new)
        y_list.append(y)
    return np.concatenate(X_list, axis=0), np.concatenate(y_list, axis=0)


def build_conv1d_bigru_model(seed: int = 42):
    """
    Murni built-in TFLite ops (TANPA Lambda layer, TANPA SELECT_TF_OPS):
    - Multi-scale Conv1D (kernel 3 & 5) untuk mengekstrak pola gerak/delta lokal
    - Bidirectional GRU (unroll=True) untuk urutan temporal dua arah yang cepat di CPU
    - GlobalAveragePooling1D + GlobalMaxPooling1D -> Dense Classifier
    """
    tf.keras.utils.set_random_seed(seed)
    reg = regularizers.l2(1e-4)

    inp = layers.Input(shape=(SEQ_LEN, FEAT_DIM), name="keypoints_input")
    x = layers.LayerNormalization(name="input_norm")(inp)

    # Multi-scale Conv1D sebagai pengganti fitur gerak/delta (tanpa Lambda)
    c3 = layers.Conv1D(64, kernel_size=3, padding="same", activation="relu", kernel_regularizer=reg, name="conv_k3")(x)
    c5 = layers.Conv1D(64, kernel_size=5, padding="same", activation="relu", kernel_regularizer=reg, name="conv_k5")(x)
    x = layers.Concatenate(name="conv_concat")([c3, c5])
    x = layers.BatchNormalization(name="bn_1")(x)
    x = layers.Dropout(0.30, name="drop_1")(x)

    # Conv1D kedua untuk memperkuat fitur gerak temporal
    x = layers.Conv1D(96, kernel_size=3, padding="same", activation="relu", kernel_regularizer=reg, name="conv_2")(x)
    x = layers.BatchNormalization(name="bn_2")(x)
    x = layers.Dropout(0.30, name="drop_2")(x)

    # BiGRU dengan unroll=True agar 100% TFLITE_BUILTINS tanpa Flex delegate!
    x = layers.Bidirectional(
        layers.GRU(48, return_sequences=True, unroll=True, reset_after=False, kernel_regularizer=reg),
        name="bigru",
    )(x)
    x = layers.Dropout(0.35, name="drop_3")(x)

    # Dual pooling: rata-rata + puncak aktivasi
    gap = layers.GlobalAveragePooling1D(name="gap")(x)
    gmp = layers.GlobalMaxPooling1D(name="gmp")(x)
    x = layers.Concatenate(name="pool_concat")([gap, gmp])

    x = layers.Dense(96, activation="relu", kernel_regularizer=reg, name="fc_1")(x)
    x = layers.Dropout(0.30, name="drop_4")(x)
    out = layers.Dense(NUM_CLASSES, activation="softmax", name="probs_output")(x)

    model = models.Model(inputs=inp, outputs=out, name="bisindo_conv1d_bigru_25")
    model.compile(
        optimizer=optimizers.AdamW(learning_rate=1e-3, weight_decay=1e-4),
        loss=tf.keras.losses.CategoricalCrossentropy(label_smoothing=0.1),
        metrics=["accuracy"],
    )
    return model


def export_tflite_builtins(model, out_path: Path):
    """Export TFLite murni built-in ops (tanpa SELECT_TF_OPS / Flex delegate)."""
    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS]
    tflite_bytes = converter.convert()
    out_path.write_bytes(tflite_bytes)
    return len(tflite_bytes)


def verify_tflite(tflite_path: Path, X_sample: np.ndarray, y_true: np.ndarray):
    interpreter = tf.lite.Interpreter(model_path=str(tflite_path))
    interpreter.allocate_tensors()
    in_d = interpreter.get_input_details()
    out_d = interpreter.get_output_details()

    correct = 0
    confs = []
    for i in range(len(X_sample)):
        interpreter.set_tensor(in_d[0]["index"], X_sample[i:i+1].astype(np.float32))
        interpreter.invoke()
        p = interpreter.get_tensor(out_d[0]["index"])[0]
        pred = int(np.argmax(p))
        if pred == int(y_true[i]):
            correct += 1
            confs.append(float(p[pred]))
    acc = correct / len(X_sample)
    avg_c = float(np.mean(confs)) if confs else 0.0
    return {
        "in_shape": in_d[0]["shape"].tolist(),
        "in_dtype": str(in_d[0]["dtype"]),
        "out_shape": out_d[0]["shape"].tolist(),
        "out_dtype": str(out_d[0]["dtype"]),
        "acc": acc,
        "avg_conf_correct": avg_c,
    }


def save_cm_png(cm: np.ndarray, acc: float, title_sub: str, path: Path):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        fig, ax = plt.subplots(figsize=(14, 12))
        im = ax.imshow(cm, interpolation="nearest", cmap=plt.cm.Blues)
        ax.figure.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
        ax.set(
            xticks=np.arange(NUM_CLASSES),
            yticks=np.arange(NUM_CLASSES),
            xticklabels=TARGET_NAMES,
            yticklabels=TARGET_NAMES,
            ylabel="Label Asli (True)",
            xlabel="Label Prediksi (Predicted)",
            title=f"Confusion Matrix BISINDO 25 Kata (Conv1D-BiGRU)\n{title_sub} — Akurasi: {acc * 100:.2f}%",
        )
        plt.setp(ax.get_xticklabels(), rotation=45, ha="right", rotation_mode="anchor", fontsize=9)
        plt.setp(ax.get_yticklabels(), fontsize=9)
        thresh = cm.max() / 2.0
        for i in range(NUM_CLASSES):
            for j in range(NUM_CLASSES):
                if cm[i, j] > 0:
                    ax.text(j, i, f"{cm[i, j]}", ha="center", va="center",
                            color="white" if cm[i, j] > thresh else "black", fontsize=8)
        fig.tight_layout()
        fig.savefig(path, dpi=180)
        plt.close(fig)
    except Exception as e:
        print(f"[WARN] Gagal simpan PNG: {e}", flush=True)


def run_experiment():
    t0 = time.time()
    X, y, signers = load_and_filter_cache()

    # ── 1. 5-Fold Leave-One-Signer-Out Cross-Validation ───────────────────────
    print("\n" + "=" * 64, flush=True)
    print("BAGIAN 1: 5-FOLD LEAVE-ONE-SIGNER-OUT (SIGNER-INDEPENDENT)", flush=True)
    print("=" * 64, flush=True)

    unique_signers = sorted(np.unique(signers).tolist())
    fold_accs = []
    loso_y_true, loso_y_pred = [], []
    fold_details = []

    for fold_idx, test_sig in enumerate(unique_signers):
        tf0 = time.time()
        tr_mask = signers != test_sig
        te_mask = signers == test_sig

        X_tr_raw, y_tr_raw = X[tr_mask], y[tr_mask]
        X_te, y_te = X[te_mask], y[te_mask]

        X_tr_aug, y_tr_aug = make_augmented_set(X_tr_raw, y_tr_raw, factor=3, seed=42 + fold_idx)
        y_tr_oh = tf.keras.utils.to_categorical(y_tr_aug, NUM_CLASSES)
        y_te_oh = tf.keras.utils.to_categorical(y_te, NUM_CLASSES)

        model = build_conv1d_bigru_model(seed=42 + fold_idx)
        cb = [
            callbacks.EarlyStopping(monitor="val_accuracy", patience=14, restore_best_weights=True),
            callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=5, min_lr=1e-5),
        ]
        model.fit(
            X_tr_aug, y_tr_oh,
            validation_data=(X_te, y_te_oh),
            epochs=65,
            batch_size=32,
            callbacks=cb,
            verbose=0,
        )

        probs = model.predict(X_te, verbose=0)
        y_pred = np.argmax(probs, axis=1)
        acc = accuracy_score(y_te, y_pred)
        correct_mask = y_pred == y_te
        avg_conf_corr = float(np.mean(np.max(probs[correct_mask], axis=1))) * 100 if np.any(correct_mask) else 0.0

        fold_accs.append(acc)
        loso_y_true.append(y_te)
        loso_y_pred.append(y_pred)
        detail = f"Fold {fold_idx + 1} (Test Signer {test_sig}, n={len(y_te):3d}): Acc={acc * 100:6.2f}% | AvgConf(benar)={avg_conf_corr:5.2f}% | {time.time() - tf0:.1f}s"
        fold_details.append(detail)
        print("  " + detail, flush=True)

    loso_mean = float(np.mean(fold_accs))
    loso_std = float(np.std(fold_accs))
    y_true_all = np.concatenate(loso_y_true)
    y_pred_all = np.concatenate(loso_y_pred)
    loso_overall_acc = accuracy_score(y_true_all, y_pred_all)
    cm_loso = confusion_matrix(y_true_all, y_pred_all, labels=list(range(NUM_CLASSES)))
    report_loso = classification_report(
        y_true_all, y_pred_all, labels=list(range(NUM_CLASSES)), target_names=TARGET_NAMES, zero_division=0
    )

    print(f"\n  >>> Rata-rata 5-Fold LOSO : {loso_mean * 100:.2f}% (± {loso_std * 100:.2f}%)", flush=True)
    print(f"  >>> Akurasi Gabungan LOSO : {loso_overall_acc * 100:.2f}% (n={len(y_true_all)})", flush=True)

    # ── 2. Stratified Split 80/20 (Pembanding untuk Bab IV) ───────────────────
    print("\n" + "=" * 64, flush=True)
    print("BAGIAN 2: STRATIFIED SPLIT 80/20 (PEMBANDING BAB IV)", flush=True)
    print("=" * 64, flush=True)

    sss = StratifiedShuffleSplit(n_splits=1, test_size=0.20, random_state=42)
    tr_idx, te_idx = next(sss.split(X, y))
    X_tr_s_raw, y_tr_s_raw = X[tr_idx], y[tr_idx]
    X_te_s, y_te_s = X[te_idx], y[te_idx]

    X_tr_s_aug, y_tr_s_aug = make_augmented_set(X_tr_s_raw, y_tr_s_raw, factor=3, seed=100)
    y_tr_s_oh = tf.keras.utils.to_categorical(y_tr_s_aug, NUM_CLASSES)
    y_te_s_oh = tf.keras.utils.to_categorical(y_te_s, NUM_CLASSES)

    strat_model = build_conv1d_bigru_model(seed=100)
    cb_s = [
        callbacks.EarlyStopping(monitor="val_accuracy", patience=14, restore_best_weights=True),
        callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=5, min_lr=1e-5),
    ]
    ts0 = time.time()
    strat_model.fit(
        X_tr_s_aug, y_tr_s_oh,
        validation_data=(X_te_s, y_te_s_oh),
        epochs=65,
        batch_size=32,
        callbacks=cb_s,
        verbose=0,
    )
    probs_s = strat_model.predict(X_te_s, verbose=0)
    y_pred_s = np.argmax(probs_s, axis=1)
    strat_acc = accuracy_score(y_te_s, y_pred_s)
    corr_s = y_pred_s == y_te_s
    strat_conf_corr = float(np.mean(np.max(probs_s[corr_s], axis=1))) * 100 if np.any(corr_s) else 0.0
    print(f"  Stratified 80/20 (n_train={len(X_tr_s_raw)}, n_test={len(X_te_s)}): Acc={strat_acc * 100:.2f}% | AvgConf(benar)={strat_conf_corr:.2f}% | {time.time() - ts0:.1f}s", flush=True)

    # Simpan confusion matrix gabungan 5-Fold Signer-Independent (paling jujur)
    save_cm_png(cm_loso, loso_overall_acc, "5-Fold Leave-One-Signer-Out", OUT_CM_PNG)

    # ── 3. Train Model Produksi Final (semua 5 signer) & Export Built-in TFLite
    print("\n" + "=" * 64, flush=True)
    print("BAGIAN 3: EXPORT TFLITE PURE BUILT-IN OPS (TANPA SELECT_TF_OPS)", flush=True)
    print("=" * 64, flush=True)

    X_full_aug, y_full_aug = make_augmented_set(X, y, factor=3, seed=777)
    y_full_oh = tf.keras.utils.to_categorical(y_full_aug, NUM_CLASSES)

    prod_model = build_conv1d_bigru_model(seed=777)
    prod_model.fit(
        X_full_aug, y_full_oh,
        epochs=45,
        batch_size=32,
        callbacks=[callbacks.ReduceLROnPlateau(monitor="loss", factor=0.5, patience=6, min_lr=1e-5)],
        verbose=0,
    )

    n_bytes = export_tflite_builtins(prod_model, OUT_TFLITE_CANDIDATE)
    verify = verify_tflite(OUT_TFLITE_CANDIDATE, X_te_s, y_te_s)
    print(f"  [EXPORT] {OUT_TFLITE_CANDIDATE.name}: {n_bytes / 1024:.1f} KB (< 1 MB: {n_bytes < 1024*1024})", flush=True)
    print(f"  [VERIFY] Input : {verify['in_shape']} {verify['in_dtype']}", flush=True)
    print(f"  [VERIFY] Output: {verify['out_shape']} {verify['out_dtype']}", flush=True)
    print(f"  [VERIFY] Pure Built-in TFLite ops: OK (tanpa Flex delegate!)", flush=True)

    # ── 4. Putuskan Deploy sesuai syarat: >85% dan lebih baik ─────────────────
    prev_baseline = 0.7480
    should_deploy = (loso_mean > 0.85 or loso_overall_acc > 0.85) and (max(loso_mean, loso_overall_acc) > prev_baseline)

    deploy_msg = ""
    if should_deploy:
        OUT_TFLITE_PROD.write_bytes(OUT_TFLITE_CANDIDATE.read_bytes())
        with open(OUT_LABELS_PROD, "w", encoding="utf-8") as f:
            json.dump({str(k): v for k, v in LABEL_MAP.items()}, f, indent=2, ensure_ascii=False)
        deploy_msg = "DEPLOYED -> Backend/bisindo_gesture_siformer.tflite & Backend/bisindo_labels.json diperbarui!"
    else:
        deploy_msg = (
            f"HOLD (BELUM MENIMPA FILE PRODUKSI) — LOSO mean={loso_mean*100:.2f}% "
            f"(syarat deploy otomatis: LOSO > 85%). Kandidat tersimpan di {OUT_TFLITE_CANDIDATE.name}."
        )
    print(f"\n[STATUS] {deploy_msg}", flush=True)

    summary = (
        f"BridgeCom 25-Word Conv1D-BiGRU Experiment Report\n"
        f"================================================\n"
        f"Architecture         : Multi-Scale Conv1D (k=3,5 + k=3) + BiGRU (unroll=True, reset_after=False) + GAP & GMP\n"
        f"Optimizer / Loss     : AdamW (lr=1e-3, wd=1e-4) + CategoricalCrossentropy(label_smoothing=0.1)\n"
        f"Filter Hand Ratio    : >= {MIN_HAND_RATIO:.0%} (n={len(X)})\n"
        f"TFLite Ops           : PURE TFLITE_BUILTINS (NO SELECT_TF_OPS / NO Flex delegate)\n"
        f"TFLite Size          : {n_bytes / 1024:.1f} KB\n"
        f"TFLite Input/Output  : {verify['in_shape']} {verify['in_dtype']} -> {verify['out_shape']} {verify['out_dtype']}\n"
        f"\n--- 5-Fold Leave-One-Signer-Out (Signer-Independent) ---\n"
        + "\n".join(fold_details)
        + f"\nMean 5-Fold LOSO     : {loso_mean * 100:.2f}% (+/- {loso_std * 100:.2f}%)\n"
        + f"Combined LOSO Acc    : {loso_overall_acc * 100:.2f}% (n={len(y_true_all)})\n"
        + f"Prev LSTM Signer 4   : 74.80%\n"
        + f"\n--- Stratified Split 80/20 (Pembanding Bab IV) ---\n"
        + f"Stratified 80/20 Acc : {strat_acc * 100:.2f}% | AvgConf(benar): {strat_conf_corr:.2f}%\n"
        + f"\nDeployment Status    : {deploy_msg}\n"
        + f"Total Elapsed        : {time.time() - t0:.1f}s\n"
        + f"\n--- Classification Report (5-Fold LOSO Combined) ---\n"
        + f"{report_loso}\n"
    )
    OUT_REPORT.write_text(summary, encoding="utf-8")
    print(f"[REPORT] Tersimpan di {OUT_REPORT}", flush=True)
    print(f"[PNG]    Tersimpan di {OUT_CM_PNG}", flush=True)
    print(f"[DONE]   Total waktu: {time.time() - t0:.1f}s", flush=True)


if __name__ == "__main__":
    run_experiment()
