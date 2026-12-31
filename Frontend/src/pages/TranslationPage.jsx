import { useState, useEffect, useRef, useCallback } from "react";
import { KioskLayout } from "../components/layout/KioskLayout";
import { GestureGuideModal } from "../components/GestureGuideModal";
import {
  drawLandmarksOnCanvas,
  initHybridMediaPipe,
  runHybridDetection,
} from "../utils/hybridMediaPipe";
import {
  AlertIcon,
  ArrowLeftIcon,
  BookIcon,
  CheckCircleIcon,
  LockIcon,
  MoonIcon,
  VolumeOffIcon,
  VolumeOnIcon,
} from "../components/Icons";

const WS_BADGE_MAP = {
  connected: {
    text: "WebSocket Terhubung",
    cls: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
    dot: "bg-emerald-400",
  },
  connecting: {
    text: "Menyambungkan...",
    cls: "bg-blue-500/20 text-blue-300 border-blue-500/40",
    dot: "bg-blue-400 animate-pulse",
  },
  reconnecting: {
    text: "Menyambung Ulang...",
    cls: "bg-amber-500/20 text-amber-300 border-amber-500/40",
    dot: "bg-amber-400 animate-pulse",
  },
  disconnected: {
    text: "WebSocket Nonaktif",
    cls: "bg-slate-700/60 text-slate-400 border-slate-600",
    dot: "bg-slate-500",
  },
};

export function TranslationPage({ onBack }) {
  const [cameraOn, setCameraOn] = useState(false);
  const [isCameraLoading, setIsCameraLoading] = useState(false);
  const [wsStatus, setWsStatus] = useState("disconnected");
  const [sessionRole, setSessionRole] = useState("host");
  const [systemMode, setSystemMode] = useState("idle");
  const [lastWakeMs, setLastWakeMs] = useState(null);

  const [currentWord, setCurrentWord] = useState("...");
  const [confidence, setConfidence] = useState(0);
  const [sentenceWords, setSentenceWords] = useState([]);
  const [handDetected, setHandDetected] = useState(false);
  const [fps, setFps] = useState(0);

  const [cameraError, setCameraError] = useState("");
  const [warningMsg, setWarningMsg] = useState("");
  const [visualFlash, setVisualFlash] = useState(false);

  const [buzzerConfig, setBuzzerConfig] = useState({
    muted: false,
    duration_ms: 150,
    locked_by_admin: false,
    gpio_pin: 18,
    hardware_mode: "simulation",
  });
  const [buzzerSaving, setBuzzerSaving] = useState(false);

  const [showGuideModal, setShowGuideModal] = useState(false);
  const [guideGestures, setGuideGestures] = useState([]);
  const [guideLoading, setGuideLoading] = useState(false);

  const canvasRef = useRef(null);
  const wsVideoRef = useRef(null);
  const wsResultRef = useRef(null);
  const hybridModeRef = useRef(false);
  const hybridReadyRef = useRef(false);
  const roleRef = useRef("host");
  const busyFrameRef = useRef(false);
  const fpsCounterRef = useRef({ count: 0, lastTs: 0, current: 0 });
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

  useEffect(() => {
    const loadBuzzerConfig = async () => {
      try {
        const res = await fetch("/api/buzzer/config");
        if (res.ok) {
          setBuzzerConfig(await res.json());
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
        setBuzzerConfig(await res.json());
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

      const wsVideo = new WebSocket(`${wsBase}/ws/video`);
      wsVideo.binaryType = "arraybuffer";
      wsVideoRef.current = wsVideo;

      wsVideo.onopen = () => {
        if (!isActive) return;
        reconnectAttempt = 0;
        setWsStatus("connected");
      };

      wsVideo.onmessage = (event) => {
        if (!isActive || busyFrameRef.current) return;
        busyFrameRef.current = true;
        const blob = new Blob([event.data], { type: "image/jpeg" });
        const url = URL.createObjectURL(blob);
        const img = new Image();
        img.onload = () => {
          try {
            if (isActive && canvasRef.current) {
              const canvas = canvasRef.current;
              if (canvas.width !== img.naturalWidth || canvas.height !== img.naturalHeight) {
                canvas.width = img.naturalWidth;
                canvas.height = img.naturalHeight;
              }
              const ctx = canvas.getContext("2d");
              if (ctx) {
                ctx.drawImage(img, 0, 0);
                if (hybridModeRef.current && hybridReadyRef.current && roleRef.current === "host") {
                  const { poseResult, handResult, handDetected: hasHand, kp } =
                    runHybridDetection(canvas);
                  drawLandmarksOnCanvas(ctx, canvas.width, canvas.height, poseResult, handResult);

                  const nowPerf = performance.now();
                  const fc = fpsCounterRef.current;
                  fc.count += 1;
                  if (fc.lastTs === 0) {
                    fc.lastTs = nowPerf;
                  } else if (nowPerf - fc.lastTs >= 500) {
                    fc.current = Math.round((fc.count * 1000) / (nowPerf - fc.lastTs));
                    fc.count = 0;
                    fc.lastTs = nowPerf;
                    setFps(fc.current);
                  }
                  setHandDetected(hasHand);

                  const wsRes = wsResultRef.current;
                  if (wsRes && wsRes.readyState === WebSocket.OPEN) {
                    wsRes.send(
                      JSON.stringify({
                        type: "keypoints",
                        kp: kp || [],
                        hand_detected: hasHand,
                        fps: fc.current || 20,
                      })
                    );
                  }
                }
              }
              setIsCameraLoading(false);
              setCameraError("");
            }
          } finally {
            URL.revokeObjectURL(url);
            busyFrameRef.current = false;
          }
        };
        img.onerror = () => {
          URL.revokeObjectURL(url);
          busyFrameRef.current = false;
        };
        img.src = url;
      };

      wsVideo.onerror = () => {
        if (isActive) console.error("Video WebSocket error");
      };

      wsVideo.onclose = () => {
        if (isActive) scheduleReconnect();
      };

      const wsResult = new WebSocket(`${wsBase}/ws/result`);
      wsResultRef.current = wsResult;

      wsResult.onmessage = (event) => {
        if (!isActive) return;
        try {
          const data = JSON.parse(event.data);

          if (data.type === "connected") {
            if (data.mode) setSystemMode(data.mode);
            if (data.buzzer) setBuzzerConfig(data.buzzer);
            if (data.role) {
              roleRef.current = data.role;
              setSessionRole(data.role);
            }
            if (data.ai_mode === "hybrid") {
              hybridModeRef.current = true;
              if (data.role !== "viewer") {
                initHybridMediaPipe()
                  .then(() => {
                    hybridReadyRef.current = true;
                  })
                  .catch((err) => {
                    console.error("Gagal memuat MediaPipe WebGL:", err);
                  });
              }
            }
            return;
          }
          if (data.type === "role_changed" && data.role) {
            roleRef.current = data.role;
            setSessionRole(data.role);
            if (data.role === "host" && hybridModeRef.current && !hybridReadyRef.current) {
              initHybridMediaPipe()
                .then(() => {
                  hybridReadyRef.current = true;
                })
                .catch((err) => {
                  console.error("Gagal memuat MediaPipe WebGL:", err);
                });
            }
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
        if (isActive) console.error("Result WebSocket error");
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

  const wsBadge = WS_BADGE_MAP[wsStatus];

  return (
    <KioskLayout>
      <header className="bg-slate-900 border-b border-slate-700 px-3 sm:px-4 py-2.5 shrink-0 flex flex-col gap-2">
        <div className="flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <button
              type="button"
              onClick={onBack}
              title="Kembali ke Beranda"
              aria-label="Kembali ke Beranda"
              className="inline-flex items-center justify-center w-8 h-8 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 hover:text-white border border-slate-600 transition-colors shrink-0"
            >
              <ArrowLeftIcon size={16} />
            </button>
            <h1 className="text-sm sm:text-base font-bold text-[#00BFFF] truncate">
              BRIDGECOM
              <span className="hidden sm:inline text-slate-400 font-medium">
                {" "}
                &bull; Translation Mode
              </span>
            </h1>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
            <button
              type="button"
              disabled={buzzerSaving || buzzerConfig.locked_by_admin}
              onClick={handleToggleBuzzerMute}
              className={`inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 sm:px-3 py-1.5 rounded-lg border transition-colors ${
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
              {buzzerConfig.locked_by_admin ? (
                <>
                  <LockIcon size={14} />
                  <span className="hidden sm:inline">
                    {buzzerConfig.muted ? "Mute" : "Buzzer"} (Admin)
                  </span>
                </>
              ) : buzzerConfig.muted ? (
                <>
                  <VolumeOffIcon size={14} />
                  <span>Mute</span>
                </>
              ) : (
                <>
                  <VolumeOnIcon size={14} />
                  <span>Buzzer</span>
                </>
              )}
            </button>

            <button
              type="button"
              onClick={handleOpenGuide}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-white bg-[#005DFF] hover:bg-[#38B6FF] border border-[#38B6FF]/50 px-2.5 sm:px-3 py-1.5 rounded-lg transition-colors"
            >
              <BookIcon size={14} />
              <span>Panduan</span>
            </button>
          </div>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <span
            className={`inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-0.5 rounded-full border ${wsBadge.cls}`}
          >
            <span className={`w-2 h-2 rounded-full ${wsBadge.dot}`} />
            {wsBadge.text}
          </span>

          {cameraOn && (
            <span
              className={`inline-flex items-center gap-1.5 text-[11px] font-medium px-2.5 py-0.5 rounded-full border ${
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
      </header>

      <main className="flex-1 p-3 sm:p-4 flex flex-col md:flex-row gap-4 overflow-y-auto md:overflow-hidden min-h-0">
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
              {cameraOn && (
                <span
                  className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${
                    sessionRole === "host"
                      ? "bg-cyan-500/15 text-cyan-300 border-cyan-500/40"
                      : "bg-indigo-500/15 text-indigo-300 border-indigo-500/40"
                  }`}
                >
                  {sessionRole === "host" ? "Penyaji (Host)" : "Mode Penonton"}
                </span>
              )}
              <span className="text-xs text-slate-400">
                {cameraOn
                  ? sessionRole === "viewer"
                    ? "Menonton Sesi"
                    : "Kamera Aktif"
                  : "Kamera Nonaktif"}
              </span>
              {!(cameraOn && sessionRole === "viewer") && (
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
              )}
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

            {cameraOn && !isCameraLoading && !cameraError && systemMode === "standby" && (
              <div className="absolute inset-0 flex items-center justify-center pointer-events-none z-10 p-4">
                <div className="bg-slate-900/85 border border-amber-400/50 backdrop-blur-md rounded-2xl px-6 py-4 text-center shadow-2xl max-w-sm">
                  <p className="text-amber-300 font-bold text-base inline-flex items-center gap-2">
                    <MoonIcon size={17} />
                    <span>Mode Smart Standby</span>
                  </p>
                  <p className="text-slate-300 text-xs mt-1 leading-relaxed">
                    Inferensi AI diistirahatkan untuk menghemat daya &amp; menjaga suhu CPU.
                    Arahkan tangan ke kamera untuk aktif kembali.
                  </p>
                </div>
              </div>
            )}

            {cameraOn && isCameraLoading && !cameraError && (
              <div className="text-center flex flex-col items-center justify-center gap-3 z-10">
                <div className="w-10 h-10 border-4 border-blue-400/20 border-t-blue-400 rounded-full animate-spin" />
                <div>
                  <p className="text-blue-400 text-base font-semibold animate-pulse">
                    Menyiapkan Sensor Kamera...
                  </p>
                  <p className="text-slate-400 text-xs mt-1">
                    Menghubungkan aliran video &amp; modul deteksi gestur tangan
                  </p>
                </div>
              </div>
            )}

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

            {!cameraOn && (
              <div className="text-center">
                <p className="text-slate-300 text-lg font-semibold">Kamera Nonaktif</p>
                <p className="text-slate-500 text-sm mt-2">
                  Aktifkan tombol kamera di kanan atas untuk memulai penerjemahan BISINDO
                </p>
              </div>
            )}
          </div>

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
                  <span className="inline-flex items-center gap-1 text-emerald-300 font-bold">
                    <CheckCircleIcon size={13} />
                    <span>
                      Konfirmasi Visual {buzzerConfig.muted ? "(Senyap)" : "(+Buzzer)"}
                    </span>
                  </span>
                ) : (
                  <span>{confidence > 0 ? `Keyakinan ${confidence}%` : "Menunggu"}</span>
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

              {cameraOn && (
                <p
                  className={`text-xs mt-2.5 flex items-center justify-center gap-1.5 ${
                    warningMsg ? "text-amber-300" : "text-slate-400"
                  }`}
                >
                  {warningMsg ? (
                    <>
                      <AlertIcon size={13} />
                      <span>{warningMsg}</span>
                    </>
                  ) : currentWord !== "..." ? (
                    <span>Siap menerima gestur berikutnya...</span>
                  ) : (
                    <span>Arahkan tangan di depan kamera untuk menerjemahkan.</span>
                  )}
                </p>
              )}
            </div>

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

      <GestureGuideModal
        isOpen={showGuideModal}
        onClose={() => setShowGuideModal(false)}
        gestures={guideGestures}
        loading={guideLoading}
      />
    </KioskLayout>
  );
}
