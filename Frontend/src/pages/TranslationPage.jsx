import { useState, useEffect, useRef, useCallback } from "react";
import { KioskLayout } from "../components/layout/KioskLayout";

export function TranslationPage({ onBack }) {
  const [cameraOn, setCameraOn] = useState(false);
  const [isCameraLoading, setIsCameraLoading] = useState(false);
  const [wsStatus, setWsStatus] = useState("disconnected"); // disconnected | connecting | connected | reconnecting
  const [systemMode, setSystemMode] = useState("idle"); // idle | active | standby
  const [lastWakeMs, setLastWakeMs] = useState(null);

  const [currentWord, setCurrentWord] = useState("...");
  const [confidence, setConfidence] = useState(0);
  const [sentenceWords, setSentenceWords] = useState([]);
  const [handDetected, setHandDetected] = useState(false);
  const [fps, setFps] = useState(0);

  // Notifikasi peringatan & indikator visual non-audio (FR-07 & FR-09)
  const [cameraError, setCameraError] = useState("");
  const [warningMsg, setWarningMsg] = useState("");
  const [visualFlash, setVisualFlash] = useState(false);

  // Kontrol Active Buzzer GPIO 18 (FR-07 / TC-BUZ-01)
  const [buzzerConfig, setBuzzerConfig] = useState({
    muted: false,
    duration_ms: 150,
    locked_by_admin: false,
    gpio_pin: 18,
    hardware_mode: "simulation",
  });
  const [buzzerSaving, setBuzzerSaving] = useState(false);

  // Modal Katalog Panduan Gestur BISINDO (Publik, tanpa login)
  const [showGuideModal, setShowGuideModal] = useState(false);
  const [guideGestures, setGuideGestures] = useState([]);
  const [guideLoading, setGuideLoading] = useState(false);
  const [guideSearch, setGuideSearch] = useState("");

  const canvasRef = useRef(null);
  const wsVideoRef = useRef(null);
  const wsResultRef = useRef(null);
  const reconnectTimerRef = useRef(null);
  const flashTimerRef = useRef(null);
  const warningTimerRef = useRef(null);
  const lastSeqRef = useRef(0);

  const triggerVisualFlash = useCallback(() => {
    setVisualFlash(true);
    if (flashTimerRef.current) clearTimeout(flashTimerRef.current);
    flashTimerRef.current = setTimeout(() => setVisualFlash(false), 1800);
  }, []);

  const showTemporaryWarning = useCallback((msg) => {
    setWarningMsg(msg);
    if (warningTimerRef.current) clearTimeout(warningTimerRef.current);
    warningTimerRef.current = setTimeout(() => setWarningMsg(""), 3000);
  }, []);

  // Ambil konfigurasi buzzer awal
  useEffect(() => {
    const loadBuzzerConfig = async () => {
      try {
        const res = await fetch("/api/buzzer/config");
        if (res.ok) {
          const data = await res.json();
          setBuzzerConfig(data);
        }
      } catch (err) {
        console.error("Gagal memuat konfigurasi buzzer:", err);
      }
    };
    loadBuzzerConfig();
  }, []);

  const handleToggleBuzzerMute = async () => {
    if (buzzerConfig.locked_by_admin) {
      showTemporaryWarning("Kontrol buzzer sedang dikunci oleh Admin.");
      return;
    }
    setBuzzerSaving(true);
    try {
      const res = await fetch("/api/buzzer/mute", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ muted: !buzzerConfig.muted }),
      });
      if (res.ok) {
        const data = await res.json();
        setBuzzerConfig(data);
      } else if (res.status === 403) {
        showTemporaryWarning("Kontrol buzzer sedang dikunci oleh Admin.");
      }
    } catch (err) {
      console.error("Gagal mengubah status mute buzzer:", err);
      showTemporaryWarning("Gagal memperbarui status buzzer.");
    } finally {
      setBuzzerSaving(false);
    }
  };

  // Kelola koneksi WebSocket Video & Result dengan auto-reconnect (TC-WS-01)
  useEffect(() => {
    let isActive = true;
    let reconnectAttempt = 0;

    const cleanupSockets = () => {
      if (reconnectTimerRef.current) {
        clearTimeout(reconnectTimerRef.current);
        reconnectTimerRef.current = null;
      }
      if (wsVideoRef.current) {
        wsVideoRef.current.onclose = null;
        wsVideoRef.current.close();
        wsVideoRef.current = null;
      }
      if (wsResultRef.current) {
        wsResultRef.current.onclose = null;
        wsResultRef.current.close();
        wsResultRef.current = null;
      }
    };

    if (!cameraOn) {
      cleanupSockets();
      return;
    }

    const wsProto = window.location.protocol === "https:" ? "wss" : "ws";
    const wsBase = `${wsProto}://${window.location.host}`;

    const scheduleReconnect = () => {
      if (!isActive) return;
      reconnectAttempt += 1;
      const delayMs = Math.min(5000, 1000 * Math.pow(1.5, reconnectAttempt - 1));
      setWsStatus("reconnecting");
      showTemporaryWarning(
        `Koneksi WebSocket terputus. Menyambung ulang (${Math.round(delayMs / 1000)}d)...`
      );
      reconnectTimerRef.current = setTimeout(() => {
        if (isActive) connectSockets();
      }, delayMs);
    };

    const connectSockets = () => {
      cleanupSockets();
      if (!isActive) return;

      // 1. WebSocket Video Stream
      const wsVideo = new WebSocket(`${wsBase}/ws/video`);
      wsVideo.binaryType = "arraybuffer";
      wsVideoRef.current = wsVideo;

      wsVideo.onopen = () => {
        if (!isActive) return;
        reconnectAttempt = 0;
        setWsStatus("connected");
      };

      wsVideo.onmessage = (event) => {
        if (!isActive) return;
        const blob = new Blob([event.data], { type: "image/jpeg" });
        const url = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
          if (isActive && canvasRef.current) {
            const canvas = canvasRef.current;
            if (canvas.width !== img.naturalWidth || canvas.height !== img.naturalHeight) {
              canvas.width = img.naturalWidth;
              canvas.height = img.naturalHeight;
            }
            const ctx = canvas.getContext("2d");
            if (ctx) {
              ctx.drawImage(img, 0, 0);
            }
            setIsCameraLoading(false);
            setCameraError("");
          }
          URL.revokeObjectURL(url);
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
        };
        img.src = url;
      };

      wsVideo.onerror = () => {
        if (!isActive) return;
        console.error("Video WebSocket error");
      };

      wsVideo.onclose = () => {
        if (!isActive) return;
        scheduleReconnect();
      };

      // 2. WebSocket Result & Status Events
      const wsResult = new WebSocket(`${wsBase}/ws/result`);
      wsResultRef.current = wsResult;

      wsResult.onmessage = (event) => {
        if (!isActive) return;
        try {
          const data = JSON.parse(event.data);

          if (data.type === "connected") {
            if (data.mode) setSystemMode(data.mode);
            if (data.buzzer) setBuzzerConfig(data.buzzer);
            return;
          }

          if (data.type === "buzzer_config" && data.config) {
            setBuzzerConfig(data.config);
            return;
          }

          if (data.type === "camera_error") {
            setIsCameraLoading(false);
            setCameraError(data.message || "Kamera tidak tersedia / gagal diakses.");
            return;
          }

          if (data.type === "hand_status") {
            setHandDetected(Boolean(data.hand_detected));
            if (typeof data.fps === "number") setFps(data.fps);
            return;
          }

          if (data.type === "standby_status") {
            setSystemMode(data.mode || "active");
            if (typeof data.wake_latency_ms === "number") {
              setLastWakeMs(data.wake_latency_ms);
            }
            return;
          }

          if (data.type === "warning") {
            showTemporaryWarning(data.message || "Gestur tidak dikenali.");
            return;
          }

          if ((data.type === "gesture" || data.gloss) && data.gloss) {
            if (data.seq && data.seq === lastSeqRef.current) return;
            if (data.seq) lastSeqRef.current = data.seq;

            setCurrentWord(data.gloss);
            setConfidence(data.confidence ? Math.round(data.confidence * 100) : 0);
            setSentenceWords((prev) => [...prev.slice(-24), data.gloss]);
            triggerVisualFlash();
          }
        } catch (err) {
          console.error("Gagal parsing pesan WS result:", err);
        }
      };

      wsResult.onerror = () => {
        if (!isActive) return;
        console.error("Result WebSocket error");
      };
    };

    connectSockets();

    return () => {
      isActive = false;
      cleanupSockets();
    };
  }, [cameraOn, showTemporaryWarning, triggerVisualFlash]);

  useEffect(() => {
    return () => {
      if (flashTimerRef.current) clearTimeout(flashTimerRef.current);
      if (warningTimerRef.current) clearTimeout(warningTimerRef.current);
    };
  }, []);

  const handleToggleCamera = () => {
    setCameraOn((prev) => {
      const next = !prev;
      if (next) {
        setIsCameraLoading(true);
        setCameraError("");
        setWsStatus("connecting");
      } else {
        setWsStatus("disconnected");
        setIsCameraLoading(false);
        setSystemMode("idle");
        setHandDetected(false);
        setFps(0);
        setCameraError("");
        setWarningMsg("");
      }
      return next;
    });
  };

  const handleOpenGuide = async () => {
    setShowGuideModal(true);
    setGuideLoading(true);
    try {
      const res = await fetch("/api/gestures");
      if (res.ok) {
        const data = await res.json();
        setGuideGestures(Array.isArray(data) ? data : []);
      }
    } catch (err) {
      console.error("Gagal memuat katalog gestur:", err);
    } finally {
      setGuideLoading(false);
    }
  };

  const handleResetTranslation = () => {
    setCurrentWord("...");
    setConfidence(0);
    setSentenceWords([]);
    lastSeqRef.current = 0;
  };

  const wsBadge = {
    connected: { text: "WebSocket Terhubung", cls: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40", dot: "bg-emerald-400" },
    connecting: { text: "Menyambungkan...", cls: "bg-blue-500/20 text-blue-300 border-blue-500/40", dot: "bg-blue-400 animate-pulse" },
    reconnecting: { text: "Menyambung Ulang...", cls: "bg-amber-500/20 text-amber-300 border-amber-500/40", dot: "bg-amber-400 animate-pulse" },
    disconnected: { text: "WebSocket Nonaktif", cls: "bg-slate-700/60 text-slate-400 border-slate-600", dot: "bg-slate-500" },
  }[wsStatus];

  return (
    <KioskLayout>
      {/* ── TOP HEADER ── */}
      <header className="min-h-12 py-2 bg-slate-900 border-b border-slate-700 flex flex-wrap items-center justify-between gap-2 px-4 shrink-0">
        <div className="flex items-center gap-3 flex-wrap">
          <h1 className="text-base sm:text-lg font-bold text-blue-400">
            BRIDGECOM - Translation Mode
          </h1>

          {/* Status Konektivitas WebSocket */}
          <span className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full border ${wsBadge.cls}`}>
            <span className={`w-2 h-2 rounded-full ${wsBadge.dot}`} />
            {wsBadge.text}
          </span>

          {/* Status Smart Standby */}
          {cameraOn && (
            <span
              className={`inline-flex items-center gap-1.5 text-xs font-medium px-2.5 py-1 rounded-full border ${
                systemMode === "standby"
                  ? "bg-amber-500/20 text-amber-300 border-amber-500/40"
                  : "bg-cyan-500/20 text-cyan-300 border-cyan-500/40"
              }`}
            >
              {systemMode === "standby"
                ? "Smart Standby (Hemat Daya)"
                : `Mode Aktif${lastWakeMs ? ` • Wake ${lastWakeMs}ms` : ""}`}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          {/* Kontrol Mute/Unmute Active Buzzer (FR-07; durasi & tes dikelola Admin) */}
          <button
            type="button"
            disabled={buzzerSaving || buzzerConfig.locked_by_admin}
            onClick={handleToggleBuzzerMute}
            className={`text-xs font-semibold px-3 py-1.5 rounded-lg border transition-colors ${
              buzzerConfig.locked_by_admin
                ? "bg-slate-800 text-slate-400 border-slate-700 cursor-not-allowed"
                : buzzerConfig.muted
                ? "bg-rose-500/20 text-rose-300 border-rose-500/40 hover:bg-rose-500/30"
                : "bg-emerald-500/20 text-emerald-300 border-emerald-500/40 hover:bg-emerald-500/30"
            }`}
            title={
              buzzerConfig.locked_by_admin
                ? "Kontrol buzzer sedang dikunci oleh Admin"
                : `Active Buzzer GPIO ${buzzerConfig.gpio_pin} (${buzzerConfig.duration_ms}ms)`
            }
          >
            {buzzerConfig.locked_by_admin
              ? `🔒 ${buzzerConfig.muted ? "Buzzer Mute" : "Buzzer Aktif"} (Dikunci Admin)`
              : buzzerConfig.muted
              ? "🔇 Buzzer Mute"
              : "🔊 Buzzer Aktif"}
          </button>

          <button
            type="button"
            onClick={handleOpenGuide}
            className="text-xs font-semibold text-blue-200 hover:text-white bg-blue-600/30 hover:bg-blue-600/50 border border-blue-400/40 px-3 py-1.5 rounded-lg transition-colors"
          >
            📖 Panduan Gestur
          </button>

          <button
            onClick={onBack}
            className="text-xs text-slate-400 hover:text-white transition-colors px-2 py-1"
          >
            ← Kembali ke Beranda
          </button>
        </div>
      </header>

      {/* ── MAIN CONTENT ── */}
      <main className="flex-1 p-3 sm:p-4 flex flex-col md:flex-row gap-4 overflow-y-auto md:overflow-hidden min-h-0">
        {/* PANEL KAMERA */}
        <section className="flex-1 bg-slate-800 rounded-xl flex flex-col border border-slate-600 min-w-0 min-h-[340px] md:min-h-0">
          <div className="p-3 border-b border-slate-700 flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-semibold text-slate-200">Camera Control</h2>
              {cameraOn && fps > 0 && (
                <span className="text-xs font-mono bg-slate-900 text-cyan-300 px-2 py-0.5 rounded border border-slate-700">
                  {fps} FPS
                </span>
              )}
            </div>

            <div className="flex items-center gap-2.5">
              <span className="text-xs text-slate-400">
                {cameraOn ? "Kamera Aktif" : "Kamera Nonaktif"}
              </span>
              <label className="relative inline-flex items-center cursor-pointer">
                <input
                  type="checkbox"
                  className="sr-only peer"
                  checked={cameraOn}
                  onChange={handleToggleCamera}
                />
                <div className="w-14 h-7 bg-slate-600 rounded-full peer peer-checked:bg-green-500 transition-all duration-300" />
                <div
                  className={`absolute left-1 top-1 bg-white w-5 h-5 rounded-full transition-transform duration-300 ${
                    cameraOn ? "translate-x-7" : ""
                  }`}
                />
              </label>
            </div>
          </div>

          <div className="flex-1 flex items-center justify-center bg-black p-2 relative overflow-hidden">
            <canvas
              ref={canvasRef}
              className={`max-w-full max-h-full w-auto h-auto object-contain rounded-lg transition-all duration-300 ${
                cameraOn && !isCameraLoading && !cameraError
                  ? systemMode === "standby"
                    ? "opacity-45 blur-[1px]"
                    : "opacity-100"
                  : "opacity-0 absolute"
              }`}
            />

            {/* Overlay Elegan saat Mode Smart Standby */}
            {cameraOn && !isCameraLoading && !cameraError && systemMode === "standby" && (
              <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-10 p-4">
                <div className="bg-slate-900/85 border border-amber-400/50 backdrop-blur-md rounded-2xl px-6 py-4 text-center shadow-2xl max-w-sm">
                  <p className="text-amber-300 font-bold text-base">
                    🌙 Mode Smart Standby
                  </p>
                  <p className="text-slate-300 text-xs mt-1 leading-relaxed">
                    Inferensi AI diistirahatkan untuk menghemat daya &amp; menjaga suhu CPU.
                    Arahkan tangan ke kamera untuk aktif kembali.
                  </p>
                </div>
              </div>
            )}

            {/* Banner Peringatan Non-Blocking (FR-09) */}
            {warningMsg && (
              <div className="absolute top-3 left-1/2 -translate-x-1/2 z-20 bg-amber-500/95 text-slate-950 text-xs sm:text-sm font-semibold px-4 py-2 rounded-full shadow-lg">
                ⚠️ {warningMsg}
              </div>
            )}

            {/* Loading Kamera */}
            {cameraOn && isCameraLoading && !cameraError && (
              <div className="text-center flex flex-col items-center justify-center gap-3 z-10">
                <div className="w-10 h-10 border-4 border-blue-400/20 border-t-blue-400 rounded-full animate-spin" />
                <div>
                  <p className="text-blue-400 text-base font-semibold animate-pulse">
                    Menyiapkan Sensor Kamera...
                  </p>
                  <p className="text-slate-400 text-xs mt-1">
                    Menghubungkan aliran video & modul deteksi gestur tangan
                  </p>
                </div>
              </div>
            )}

            {/* Error Kamera Gagal Diakses (UC-01 / FR-09) */}
            {cameraOn && cameraError && (
              <div className="text-center max-w-md px-5 py-4 rounded-xl bg-rose-950/80 border border-rose-500/50 z-10">
                <p className="text-rose-300 text-base font-bold mb-1">
                  Kamera Tidak Tersedia / Gagal Diakses
                </p>
                <p className="text-rose-200/80 text-xs leading-relaxed">
                  {cameraError}
                </p>
                <button
                  type="button"
                  onClick={() => {
                    handleToggleCamera();
                    setTimeout(() => {
                      setIsCameraLoading(true);
                      setCameraError("");
                      setWsStatus("connecting");
                      setCameraOn(true);
                    }, 150);
                  }}
                  className="mt-3 text-xs font-semibold bg-rose-600 hover:bg-rose-500 text-white px-4 py-1.5 rounded-lg transition-colors"
                >
                  Coba Hubungkan Ulang
                </button>
              </div>
            )}

            {/* Kamera Nonaktif */}
            {!cameraOn && (
              <div className="text-center">
                <p className="text-slate-300 text-lg font-semibold">Kamera Nonaktif</p>
                <p className="text-slate-500 text-sm mt-2">
                  Aktifkan tombol kamera di kanan atas untuk memulai penerjemahan BISINDO
                </p>
              </div>
            )}
          </div>

          {/* Footer Status Tangan (UC-03 / Gambar 10) */}
          <div className="px-3 py-2 border-t border-slate-700 bg-slate-900/60 flex items-center justify-between text-xs">
            <span
              className={`inline-flex items-center gap-1.5 font-medium ${
                !cameraOn
                  ? "text-slate-500"
                  : systemMode === "standby"
                  ? "text-amber-300"
                  : handDetected
                  ? "text-emerald-400"
                  : "text-rose-400"
              }`}
            >
              <span
                className={`w-2 h-2 rounded-full ${
                  !cameraOn
                    ? "bg-slate-600"
                    : systemMode === "standby"
                    ? "bg-amber-400"
                    : handDetected
                    ? "bg-emerald-400"
                    : "bg-rose-400"
                }`}
              />
              {!cameraOn
                ? "Menunggu aktivasi kamera"
                : systemMode === "standby"
                ? "Mode Smart Standby aktif — tampilkan tangan untuk bangun"
                : handDetected
                ? "Tangan Terdeteksi"
                : "Tangan Tidak Terdeteksi"}
            </span>
            <span className="text-slate-500">Standar: BISINDO</span>
          </div>
        </section>

        {/* PANEL HASIL TERJEMAHAN */}
        <aside className="w-full md:w-96 bg-slate-800 rounded-xl flex flex-col border border-slate-600 shrink-0">
          <div className="p-3 border-b border-slate-700 flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-200">Terjemahan</h2>
            <button
              type="button"
              onClick={handleResetTranslation}
              className="text-xs font-medium text-slate-300 hover:text-white bg-slate-700 hover:bg-slate-600 px-2.5 py-1 rounded-md transition-colors"
            >
              Reset
            </button>
          </div>

          <div className="flex-1 p-4 overflow-y-auto flex flex-col gap-4">
            {/* Indikator Visual Konfirmasi Non-Audio (FR-07 / TC-BUZ-01) */}
            <div
              className={`rounded-xl border p-4 text-center transition-all duration-300 ${
                visualFlash
                  ? "bg-emerald-500/20 border-emerald-400 shadow-[0_0_25px_rgba(16,185,129,0.35)] scale-[1.01]"
                  : "bg-slate-900/70 border-slate-700"
              }`}
            >
              <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400 mb-2">
                <span>Kata Terdeteksi</span>
                {visualFlash ? (
                  <span className="text-emerald-300 font-bold">
                    ✓ Konfirmasi Visual {buzzerConfig.muted ? "(Senyap)" : "(+Buzzer)"}
                  </span>
                ) : (
                  <span>
                    {confidence > 0 ? `Keyakinan ${confidence}%` : "Menunggu"}
                  </span>
                )}
              </div>

              <p className="text-4xl font-extrabold text-white my-2 break-words">
                {currentWord}
              </p>

              {cameraOn && currentWord !== "..." && (
                <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden mt-3">
                  <div
                    className="h-full bg-emerald-400 transition-all duration-300"
                    style={{ width: `${Math.min(100, confidence)}%` }}
                  />
                </div>
              )}
            </div>

            {/* Panel Hasil Rangkaian Kata (Wireframe Gambar 10) */}
            <div className="flex-1 bg-slate-900/70 border border-slate-700 rounded-xl p-4 flex flex-col min-h-[140px]">
              <span className="text-[11px] uppercase tracking-wider text-slate-400 mb-2">
                Hasil Rangkaian Kata ({sentenceWords.length})
              </span>

              {sentenceWords.length === 0 ? (
                <p className="text-sm text-slate-500 my-auto text-center">
                  {cameraOn
                    ? "Peragakan gestur BISINDO di depan kamera (jarak 1–2 meter)..."
                    : "Aktifkan kamera untuk mulai merangkai terjemahan."}
                </p>
              ) : (
                <div className="flex flex-wrap gap-2 content-start">
                  {sentenceWords.map((word, idx) => (
                    <span
                      key={`${word}-${idx}`}
                      className="px-3 py-1.5 rounded-lg bg-blue-500/20 border border-blue-400/30 text-blue-100 text-base font-semibold"
                    >
                      {word}
                    </span>
                  ))}
                </div>
              )}
            </div>
          </div>
        </aside>
      </main>

      {/* ── MODAL PANDUAN KATALOG GESTUR BISINDO (PUBLIK) ── */}
      {showGuideModal && (
        <div
          className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowGuideModal(false);
          }}
        >
          <div className="bg-slate-900 border border-slate-700 rounded-2xl w-full max-w-3xl max-h-[85vh] flex flex-col shadow-2xl overflow-hidden">
            <div className="p-4 border-b border-slate-700 flex items-center justify-between gap-3">
              <div>
                <h2 className="text-base sm:text-lg font-bold text-white">
                  📖 Panduan Katalog Gestur BISINDO
                </h2>
                <p className="text-xs text-slate-400">
                  Daftar kosakata isyarat dan contoh video peragaan yang didukung sistem
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowGuideModal(false)}
                className="text-slate-400 hover:text-white text-xl font-bold px-2 py-1"
              >
                ×
              </button>
            </div>

            <div className="p-3 border-b border-slate-800">
              <input
                type="text"
                placeholder="Cari kata isyarat (contoh: Maaf, Makan, Terima kasih)..."
                value={guideSearch}
                onChange={(e) => setGuideSearch(e.target.value)}
                className="w-full bg-slate-800 border border-slate-700 text-slate-100 text-sm rounded-lg px-3 py-2 outline-none focus:border-blue-400"
              />
            </div>

            <div className="flex-1 overflow-y-auto p-4">
              {guideLoading ? (
                <p className="text-center text-slate-400 text-sm py-10">
                  Memuat katalog gestur...
                </p>
              ) : guideGestures.length === 0 ? (
                <p className="text-center text-slate-400 text-sm py-10">
                  Data perbendaharaan gestur tidak tersedia.
                </p>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {guideGestures
                    .filter((g) =>
                      g.name.toLowerCase().includes(guideSearch.trim().toLowerCase())
                    )
                    .map((gesture) => (
                      <div
                        key={gesture.id}
                        className="bg-slate-800/80 border border-slate-700 rounded-xl p-3 flex flex-col gap-2"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-bold text-white text-sm">
                            {gesture.name}
                          </span>
                          <span className="text-[11px] px-2 py-0.5 rounded-full bg-blue-500/20 text-blue-300 border border-blue-400/30">
                            BISINDO
                          </span>
                        </div>
                        {gesture.video_filename ? (
                          <video
                            controls
                            preload="metadata"
                            className="w-full h-36 object-cover rounded-lg bg-black"
                            src={`/api/gesture-videos/${gesture.video_filename}`}
                          />
                        ) : (
                          <div className="h-20 rounded-lg bg-slate-900/70 border border-dashed border-slate-700 flex items-center justify-center text-xs text-slate-500">
                            Video panduan belum diunggah admin
                          </div>
                        )}
                      </div>
                    ))}
                </div>
              )}
            </div>
          </div>
        </div>
      )}
    </KioskLayout>
  );
}
