import { useState, useEffect, useCallback, useRef } from "react";
import {
  AlertIcon,
  CameraIcon,
  ClockIcon,
  DashboardIcon,
  DownloadIcon,
  EditIcon,
  EyeIcon,
  EyeOffIcon,
  HandIcon,
  LockIcon,
  LogoutIcon,
  MemoryIcon,
  MenuIcon,
  PlusIcon,
  ThermometerIcon,
  TrashIcon,
  UnlockIcon,
  UserIcon,
  VolumeOffIcon,
  VolumeOnIcon,
} from "../components/Icons";
import "../styles/AdminDashboard.css";

const BUZZER_DURATION_OPTIONS = [100, 150, 250, 400, 600];

const INITIAL_STATS = {
  total_gestures: 0,
  active_time_minutes: 0,
  unique_gestures: 0,
  top_gestures: [],
};

const INITIAL_SYSTEM_STATUS = {
  camera_online: false,
  device_connected: false,
  device_name: "Raspberry Pi 4 Edge Gateway",
  platform: "-",
  cpu_temp_c: null,
  cpu_percent: 0,
  ram_percent: 0,
  ram_used_mb: 0,
  ram_total_mb: 0,
  uptime_seconds: 0,
  model_loaded: false,
  database_online: false,
  database_journal_mode: "-",
  system_mode: "idle",
  idle_seconds: 0,
  standby_timeout_seconds: 60,
  last_wake_latency_ms: null,
  active_clients: 0,
  fps: 0,
  buzzer_muted: false,
  buzzer_duration_ms: 150,
  buzzer_locked: false,
  buzzer_hardware_mode: "simulation",
};

function formatTime(isoString) {
  if (!isoString) return "";
  const date = new Date(isoString);
  if (isNaN(date.getTime())) return "";
  return `${String(date.getHours()).padStart(2, "0")}:${String(
    date.getMinutes()
  ).padStart(2, "0")}`;
}

function formatConfidence(conf) {
  if (conf === null || conf === undefined || isNaN(Number(conf))) return "-";
  const pct =
    Number(conf) <= 1 ? Math.round(Number(conf) * 100) : Math.round(Number(conf));
  return `${pct}%`;
}

export function Admindashboard({ onLogout }) {
  const API_URL = window.location.origin;

  const [activePage, setActivePage] = useState("dashboard");
  const [logs, setLogs] = useState([]);
  const [gestures, setGestures] = useState([]);
  const [stats, setStats] = useState(INITIAL_STATS);
  const [systemStatus, setSystemStatus] = useState(INITIAL_SYSTEM_STATUS);
  const [telemetryError, setTelemetryError] = useState(false);
  const [buzzerSaving, setBuzzerSaving] = useState(false);

  const [loading, setLoading] = useState(true);
  const [showClearLogModal, setShowClearLogModal] = useState(false);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [showLogoutModal, setShowLogoutModal] = useState(false);
  const [showProfileMenu, setShowProfileMenu] = useState(false);
  const [showPasswordModal, setShowPasswordModal] = useState(false);
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [showCurrentPassword, setShowCurrentPassword] = useState(false);
  const [showNewPassword, setShowNewPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [passwordError, setPasswordError] = useState("");
  const [passwordSuccess, setPasswordSuccess] = useState("");
  const [passwordLoading, setPasswordLoading] = useState(false);
  const profileMenuRef = useRef(null);

  const [showGestureModal, setShowGestureModal] = useState(false);
  const [editingGesture, setEditingGesture] = useState(null);
  const [gestureName, setGestureName] = useState("");
  const [gestureVideo, setGestureVideo] = useState(null);
  const [gestureLoading, setGestureLoading] = useState(false);

  const getToken = () => localStorage.getItem("admin_token");

  const fetchLogs = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/activity-logs`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        setLogs(await res.json());
      } else if (res.status === 401 || res.status === 403) {
        onLogout();
      }
    } catch (error) {
      console.error("Error fetch logs:", error);
    }
  }, [API_URL, onLogout]);

  const fetchGestures = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/gestures`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        setGestures(await res.json());
      } else if (res.status === 401 || res.status === 403) {
        onLogout();
      }
    } catch (error) {
      console.error("Error fetch gestures:", error);
    }
  }, [API_URL, onLogout]);

  const fetchStats = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/statistics`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        setStats(await res.json());
      }
    } catch (error) {
      console.error("Error fetch stats:", error);
    }
  }, [API_URL]);

  const fetchSystemStatus = useCallback(async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/system-status`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        setSystemStatus(await res.json());
        setTelemetryError(false);
      } else if (res.status === 401 || res.status === 403) {
        onLogout();
      } else {
        setTelemetryError(true);
      }
    } catch (error) {
      console.error("Error fetch system status:", error);
      setTelemetryError(true);
    }
  }, [API_URL, onLogout]);

  useEffect(() => {
    const loadAll = async () => {
      setLoading(true);
      await Promise.all([
        fetchLogs(),
        fetchGestures(),
        fetchStats(),
        fetchSystemStatus(),
      ]);
      setLoading(false);
    };

    loadAll();

    const interval = setInterval(() => {
      fetchLogs();
      fetchStats();
      fetchSystemStatus();
    }, 5000);

    return () => clearInterval(interval);
  }, [fetchGestures, fetchLogs, fetchStats, fetchSystemStatus]);

  useEffect(() => {
    const handleClickOutside = (event) => {
      if (profileMenuRef.current && !profileMenuRef.current.contains(event.target)) {
        setShowProfileMenu(false);
      }
    };
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  const openPasswordModal = () => {
    setShowProfileMenu(false);
    setCurrentPassword("");
    setNewPassword("");
    setConfirmPassword("");
    setPasswordError("");
    setPasswordSuccess("");
    setShowPasswordModal(true);
  };

  const closePasswordModal = () => {
    setShowPasswordModal(false);
    setCurrentPassword("");
    setNewPassword("");
    setConfirmPassword("");
    setPasswordError("");
    setPasswordSuccess("");
  };

  const handleChangePassword = async () => {
    setPasswordError("");
    setPasswordSuccess("");

    if (!currentPassword || !newPassword || !confirmPassword) {
      setPasswordError("Semua kolom password wajib diisi.");
      return;
    }
    if (newPassword.length < 6) {
      setPasswordError("Password baru minimal 6 karakter.");
      return;
    }
    if (newPassword !== confirmPassword) {
      setPasswordError("Konfirmasi password baru tidak cocok.");
      return;
    }

    try {
      setPasswordLoading(true);
      const res = await fetch(`${API_URL}/api/auth/change-password`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${getToken()}`,
        },
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        if (res.status === 401 || res.status === 403) {
          onLogout();
          return;
        }
        setPasswordError(data.detail || "Gagal mengubah password.");
        return;
      }

      setPasswordSuccess("Password berhasil diperbarui.");
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      setTimeout(() => {
        closePasswordModal();
      }, 1200);
    } catch (error) {
      console.error("Error change password:", error);
      setPasswordError("Terjadi kesalahan koneksi ke server.");
    } finally {
      setPasswordLoading(false);
    }
  };

  const handleUpdateBuzzer = async (patch) => {
    setBuzzerSaving(true);
    try {
      const res = await fetch(`${API_URL}/api/admin/buzzer/config`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${getToken()}`,
        },
        body: JSON.stringify(patch),
      });
      if (res.ok) {
        const updated = await res.json();
        setSystemStatus((prev) => ({
          ...prev,
          buzzer_muted: updated.muted,
          buzzer_duration_ms: updated.duration_ms,
          buzzer_locked: updated.locked_by_admin,
          buzzer_hardware_mode: updated.hardware_mode,
        }));
      } else if (res.status === 401 || res.status === 403) {
        onLogout();
      }
    } catch (error) {
      console.error("Gagal update buzzer:", error);
    } finally {
      setBuzzerSaving(false);
    }
  };

  const handleTestBuzzer = async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/buzzer/test`, {
        method: "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.status === 401 || res.status === 403) {
        onLogout();
      }
    } catch (error) {
      console.error("Gagal tes buzzer:", error);
    }
  };

  const handleConfirmClearLogs = async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/activity-logs`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        setLogs([]);
        fetchStats();
      } else {
        alert("Gagal menghapus log aktivitas.");
      }
    } catch (error) {
      console.error(error);
      alert("Gagal menghapus log aktivitas.");
    } finally {
      setShowClearLogModal(false);
    }
  };

  const handleDeleteLog = async (logId) => {
    try {
      const res = await fetch(`${API_URL}/api/admin/activity-logs/${logId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        setLogs((prev) => prev.filter((log) => log.id !== logId));
        fetchStats();
      }
    } catch (error) {
      console.error(error);
    }
  };

  const handleExportCSV = async () => {
    try {
      const res = await fetch(`${API_URL}/api/admin/export`, {
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        const blob = await res.blob();
        const url = window.URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `activity_logs_${new Date().toISOString().split("T")[0]}.csv`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        window.URL.revokeObjectURL(url);
      }
    } catch (error) {
      console.error(error);
    }
  };

  const handleSaveGesture = async () => {
    if (!gestureName.trim()) {
      alert("Nama gesture wajib diisi.");
      return;
    }
    if (!editingGesture && !gestureVideo) {
      alert("Video gesture wajib diupload.");
      return;
    }
    if (gestureVideo && gestureVideo.size > 20 * 1024 * 1024) {
      alert("Ukuran video terlalu besar! Maksimal 20MB. Silakan kompres video Anda.");
      return;
    }

    const formData = new FormData();
    formData.append("name", gestureName.trim());
    if (gestureVideo) {
      formData.append("video", gestureVideo);
    }

    try {
      setGestureLoading(true);
      const url = editingGesture
        ? `${API_URL}/api/admin/gestures/${editingGesture.id}`
        : `${API_URL}/api/admin/gestures`;

      const res = await fetch(url, {
        method: editingGesture ? "PUT" : "POST",
        headers: { Authorization: `Bearer ${getToken()}` },
        body: formData,
      });

      const data = await res.json();
      if (!res.ok) {
        alert(data.detail || "Gagal menyimpan gesture.");
        return;
      }

      await fetchGestures();
      closeGestureModal();
    } catch (error) {
      console.error(error);
      alert("Terjadi kesalahan koneksi ke server.");
    } finally {
      setGestureLoading(false);
    }
  };

  const handleEditGesture = (gesture) => {
    setEditingGesture(gesture);
    setGestureName(gesture.name);
    setGestureVideo(null);
    setShowGestureModal(true);
  };

  const handleDeleteGesture = async (gestureId) => {
    const confirmDelete = window.confirm(
      "Apakah kamu yakin ingin menghapus gesture ini?"
    );
    if (!confirmDelete) return;

    try {
      const res = await fetch(`${API_URL}/api/admin/gestures/${gestureId}`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${getToken()}` },
      });
      if (res.ok) {
        setGestures((prev) => prev.filter((g) => g.id !== gestureId));
      } else {
        const data = await res.json();
        alert(data.detail || "Gagal menghapus gesture.");
      }
    } catch (error) {
      console.error(error);
      alert("Terjadi kesalahan koneksi ke server.");
    }
  };

  const openAddGestureModal = () => {
    setEditingGesture(null);
    setGestureName("");
    setGestureVideo(null);
    setShowGestureModal(true);
  };

  const closeGestureModal = () => {
    setShowGestureModal(false);
    setEditingGesture(null);
    setGestureName("");
    setGestureVideo(null);
  };

  const renderDashboardPage = () => {
    const topGestures = stats.top_gestures || [];
    const maxFreq =
      topGestures.length > 0 ? Math.max(...topGestures.map((g) => g.count), 1) : 1;
    const cpuTempHigh =
      systemStatus.cpu_temp_c !== null && systemStatus.cpu_temp_c >= 70;
    const modeLabel =
      { active: "Aktif", standby: "Smart Standby", idle: "Idle" }[
        systemStatus.system_mode
      ] || "Idle";

    return (
      <div className="page-container">
        <div className="page-heading">
          <div>
            <h1>Dashboard Overview</h1>
            <p>
              Monitor sistem BridgeCom secara real-time • {systemStatus.device_name} (
              {systemStatus.platform})
            </p>
          </div>

          <div className="system-online-indicator">
            <span
              className={
                !telemetryError && systemStatus.device_connected
                  ? "online-dot"
                  : "offline-dot"
              }
            />
            {telemetryError
              ? "Perangkat Terputus / Data Tidak Tersedia"
              : systemStatus.device_connected
              ? `System Online (${modeLabel})`
              : "System Offline"}
          </div>
        </div>

        {telemetryError && (
          <div className="telemetry-error-banner" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <AlertIcon size={16} />
            <span>
              Perangkat Terputus / Data Tidak Tersedia — gagal mengambil data telemetri dari server backend.
            </span>
          </div>
        )}

        <div className="stats-grid">
          <div className="stat-card">
            <div className="stat-info">
              <span className="stat-label">Total Gesture Terdeteksi</span>
              <strong>{stats.total_gestures}</strong>
              <small>{stats.unique_gestures} jenis kata unik</small>
            </div>
            <div className="stat-icon">
              <HandIcon />
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-info">
              <span className="stat-label">Waktu Aktif Sistem</span>
              <strong>{stats.active_time_minutes}</strong>
              <small>Menit (Uptime)</small>
            </div>
            <div className="stat-icon">
              <ClockIcon />
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-info">
              <span className="stat-label">Suhu CPU &amp; Beban</span>
              <strong className={cpuTempHigh ? "text-offline" : ""}>
                {systemStatus.cpu_temp_c !== null ? `${systemStatus.cpu_temp_c}°C` : "N/A"}
              </strong>
              <small>CPU Load: {systemStatus.cpu_percent}%</small>
            </div>
            <div className="stat-icon">
              <ThermometerIcon />
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-info">
              <span className="stat-label">Utilisasi RAM</span>
              <strong>{systemStatus.ram_percent}%</strong>
              <small>
                {Math.round(systemStatus.ram_used_mb)} / {Math.round(systemStatus.ram_total_mb)} MB
              </small>
            </div>
            <div className="stat-icon">
              <MemoryIcon />
            </div>
          </div>

          <div className="stat-card">
            <div className="stat-info">
              <span className="stat-label">Mode Edge &amp; Kamera</span>
              <strong className={systemStatus.camera_online ? "text-online" : "text-offline"}>
                {systemStatus.camera_online ? modeLabel : "Kamera Off"}
              </strong>
              <small>
                {systemStatus.camera_online
                  ? `${systemStatus.fps} FPS • ${systemStatus.active_clients} klien`
                  : "Menunggu sesi kamera"}
              </small>
            </div>
            <div className="stat-icon">
              <CameraIcon />
            </div>
          </div>
        </div>

        <div className="dashboard-content-grid">
          <div className="content-card log-card">
            <div className="card-header">
              <h2>Log Aktivitas Terbaru</h2>

              <div className="card-actions">
                <button className="export-button" onClick={handleExportCSV}>
                  <DownloadIcon />
                  Export CSV
                </button>

                <button
                  className="delete-all-button"
                  disabled={logs.length === 0}
                  onClick={() => setShowClearLogModal(true)}
                >
                  <TrashIcon />
                  Hapus Semua
                </button>
              </div>
            </div>

            <div className="log-table-wrapper">
              <table className="log-table">
                <thead>
                  <tr>
                    <th>Waktu</th>
                    <th>Aktivitas</th>
                    <th>Confidence</th>
                    <th>Aksi</th>
                  </tr>
                </thead>

                <tbody>
                  {loading ? (
                    <tr>
                      <td colSpan="4" className="empty-table">Memuat data...</td>
                    </tr>
                  ) : logs.length === 0 ? (
                    <tr>
                      <td colSpan="4" className="empty-table">
                        Belum ada aktivitas terjemahan tercatat.
                      </td>
                    </tr>
                  ) : (
                    logs.map((item) => (
                      <tr key={item.id}>
                        <td className="time-cell">{formatTime(item.timestamp)}</td>
                        <td>
                          <span className="gesture-badge">{item.gesture_text}</span>
                        </td>
                        <td>
                          <span className="conf-badge">{formatConfidence(item.confidence)}</span>
                        </td>
                        <td>
                          <button
                            className="small-delete-button"
                            title="Hapus log ini"
                            onClick={() => handleDeleteLog(item.id)}
                          >
                            <TrashIcon />
                          </button>
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>

          <div className="content-card status-card">
            <h2>Status System &amp; Hardware</h2>

            <div className="status-list">
              <div className="status-item">
                <span>Kamera USB</span>
                <strong className={systemStatus.camera_online ? "status-online" : "status-offline"}>
                  {systemStatus.camera_online ? "Online" : "Offline"}
                  <i />
                </strong>
              </div>

              <div className="status-item">
                <span>Perangkat Edge</span>
                <strong
                  className={
                    !telemetryError && systemStatus.device_connected
                      ? "status-online"
                      : "status-offline"
                  }
                >
                  {!telemetryError && systemStatus.device_connected ? "Terhubung" : "Terputus"}
                  <i />
                </strong>
              </div>

              <div className="status-item">
                <span>Model AI (TFLite)</span>
                <strong className={systemStatus.model_loaded ? "status-online" : "status-offline"}>
                  {systemStatus.model_loaded ? "Aktif" : "Tidak Aktif"}
                  <i />
                </strong>
              </div>

              <div className="status-item">
                <span>Database SQLite</span>
                <strong className={systemStatus.database_online ? "status-online" : "status-offline"}>
                  {systemStatus.database_online
                    ? `Terkoneksi (${systemStatus.database_journal_mode})`
                    : "Terputus"}
                  <i />
                </strong>
              </div>

              <div className="status-item">
                <span>Smart Standby ({systemStatus.standby_timeout_seconds}s)</span>
                <strong className="status-online">
                  {modeLabel}
                  {systemStatus.last_wake_latency_ms !== null
                    ? ` (${systemStatus.last_wake_latency_ms}ms)`
                    : ""}
                  <i />
                </strong>
              </div>
            </div>

            <div className="buzzer-panel">
              <div className="buzzer-panel-header">
                <span>Active Buzzer (GPIO 18)</span>
                <small>{systemStatus.buzzer_hardware_mode}</small>
              </div>
              <div className="buzzer-controls-row">
                <button
                  type="button"
                  disabled={buzzerSaving}
                  className={systemStatus.buzzer_muted ? "buzzer-btn muted" : "buzzer-btn active"}
                  onClick={() => handleUpdateBuzzer({ muted: !systemStatus.buzzer_muted })}
                  style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 6 }}
                >
                  {systemStatus.buzzer_muted ? (
                    <>
                      <VolumeOffIcon size={14} /> Mute
                    </>
                  ) : (
                    <>
                      <VolumeOnIcon size={14} /> Aktif
                    </>
                  )}
                </button>

                <select
                  aria-label="Durasi bunyi buzzer admin"
                  disabled={buzzerSaving}
                  value={systemStatus.buzzer_duration_ms}
                  onChange={(e) => handleUpdateBuzzer({ duration_ms: Number(e.target.value) })}
                  className="buzzer-select"
                >
                  {BUZZER_DURATION_OPTIONS.map((ms) => (
                    <option key={ms} value={ms}>{ms} ms</option>
                  ))}
                </select>

                <button
                  type="button"
                  disabled={buzzerSaving}
                  className="buzzer-test-btn"
                  onClick={handleTestBuzzer}
                >
                  Tes
                </button>
              </div>

              <button
                type="button"
                disabled={buzzerSaving}
                className={systemStatus.buzzer_locked ? "buzzer-lock-btn locked" : "buzzer-lock-btn"}
                onClick={() => handleUpdateBuzzer({ locked_by_admin: !systemStatus.buzzer_locked })}
                style={{ display: "inline-flex", alignItems: "center", justifyContent: "center", gap: 6 }}
              >
                {systemStatus.buzzer_locked ? (
                  <>
                    <LockIcon size={14} /> Kontrol User Dikunci (Klik untuk Buka)
                  </>
                ) : (
                  <>
                    <UnlockIcon size={14} /> Izinkan User Mute/Unmute (Klik untuk Kunci)
                  </>
                )}
              </button>
            </div>
          </div>
        </div>

        <div className="content-card chart-card">
          <div className="card-header">
            <h2>Statistik Frekuensi Kata Terdeteksi</h2>
            <span className="gesture-total">Top {topGestures.length} Kosakata</span>
          </div>

          {topGestures.length === 0 ? (
            <div className="empty-table">Data analitik belum mencukupi.</div>
          ) : (
            <div className="freq-chart-list">
              {topGestures.map((item) => {
                const widthPct = Math.max(6, Math.round((item.count / maxFreq) * 100));
                return (
                  <div key={item.gesture} className="freq-bar-row">
                    <span className="freq-label">{item.gesture}</span>
                    <div className="freq-track">
                      <div className="freq-fill" style={{ width: `${widthPct}%` }} />
                    </div>
                    <strong className="freq-count">{item.count}x</strong>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    );
  };

  const renderGesturePage = () => (
    <div className="page-container">
      <div className="page-heading">
        <div>
          <h1>Daftar Gesture</h1>
          <p>
            Kelola katalog referensi kosakata &amp; video panduan peragaan BISINDO untuk pengguna
          </p>
        </div>

        <div className="gesture-page-actions">
          <div className="gesture-total">{gestures.length} Gesture</div>
          <button className="add-gesture-button" onClick={openAddGestureModal}>
            <PlusIcon />
            Tambah Gesture
          </button>
        </div>
      </div>

      <div className="gesture-table-card">
        <div className="gesture-table-wrapper">
          <table className="gesture-table">
            <thead>
              <tr>
                <th>No</th>
                <th>Nama Gesture</th>
                <th>Video Gesture</th>
                <th>Status</th>
                <th>Aksi</th>
              </tr>
            </thead>

            <tbody>
              {gestures.length === 0 ? (
                <tr>
                  <td colSpan="5" className="empty-table">Belum ada gesture.</td>
                </tr>
              ) : (
                gestures.map((gesture, index) => (
                  <tr key={gesture.id}>
                    <td>{index + 1}</td>
                    <td>
                      <strong className="gesture-name">{gesture.name}</strong>
                    </td>
                    <td>
                      {gesture.video_filename ? (
                        <video
                          className="gesture-video"
                          controls
                          preload="metadata"
                          src={`/api/gesture-videos/${gesture.video_filename}`}
                        />
                      ) : (
                        <span className="no-video">Video tidak tersedia</span>
                      )}
                    </td>
                    <td>
                      <span className="active-badge">Aktif</span>
                    </td>
                    <td>
                      <div className="gesture-actions">
                        <button
                          className="edit-button"
                          onClick={() => handleEditGesture(gesture)}
                        >
                          <EditIcon />
                          Edit
                        </button>
                        <button
                          className="gesture-delete-button"
                          onClick={() => handleDeleteGesture(gesture.id)}
                        >
                          <TrashIcon />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );

  return (
    <>
      <div className="admin-root">
        <aside className={sidebarOpen ? "sidebar" : "sidebar closed"}>
          <div className="brand">
            <div className="brand-icon">
              <img src="/assets/Bridge.png" alt="BridgeCom Logo" />
            </div>
            <span className="brand-text">BridgeCom</span>
          </div>

          <nav className="sidebar-menu">
            <button
              className={activePage === "dashboard" ? "menu-button active" : "menu-button"}
              onClick={() => setActivePage("dashboard")}
            >
              <DashboardIcon />
              <span className="menu-text">Dashboard</span>
            </button>

            <button
              className={activePage === "gestures" ? "menu-button active" : "menu-button"}
              onClick={() => setActivePage("gestures")}
            >
              <HandIcon />
              <span className="menu-text">Daftar Gesture</span>
            </button>
          </nav>
        </aside>

        <main className="main-area">
          <header className="top-header">
            <button
              className="menu-toggle"
              onClick={() => setSidebarOpen(!sidebarOpen)}
            >
              <MenuIcon />
            </button>

            <div className="admin-profile-wrapper" ref={profileMenuRef}>
              <button
                type="button"
                className="admin-profile"
                onClick={() => setShowProfileMenu((prev) => !prev)}
                aria-expanded={showProfileMenu}
                aria-haspopup="menu"
              >
                <div className="admin-avatar">
                  <UserIcon />
                </div>
                <span>Admin</span>
              </button>

              {showProfileMenu && (
                <div className="admin-dropdown" role="menu">
                  <button
                    type="button"
                    className="admin-dropdown-item"
                    role="menuitem"
                    onClick={openPasswordModal}
                  >
                    <LockIcon size={15} />
                    <span>Ganti Password</span>
                  </button>

                  <div className="admin-dropdown-divider" />

                  <button
                    type="button"
                    className="admin-dropdown-item danger"
                    role="menuitem"
                    onClick={() => {
                      setShowProfileMenu(false);
                      setShowLogoutModal(true);
                    }}
                  >
                    <LogoutIcon size={15} />
                    <span>Logout</span>
                  </button>
                </div>
              )}
            </div>
          </header>

          {activePage === "dashboard" ? renderDashboardPage() : renderGesturePage()}
        </main>
      </div>

      {showClearLogModal && (
        <div
          className="modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowClearLogModal(false);
          }}
        >
          <div className="logout-modal">
            <div className="logout-icon-wrap">
              <TrashIcon size={26} />
            </div>
            <h3>Hapus Semua Log Aktivitas?</h3>
            <p>
              Seluruh rekaman riwayat deteksi di basis data SQLite akan dihapus secara permanen.
            </p>
            <div className="logout-actions">
              <button
                className="logout-cancel-btn"
                onClick={() => setShowClearLogModal(false)}
              >
                Batal
              </button>
              <button
                className="logout-confirm-btn"
                onClick={handleConfirmClearLogs}
              >
                Ya, Hapus Semua
              </button>
            </div>
          </div>
        </div>
      )}

      {showPasswordModal && (
        <div
          className="modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) closePasswordModal();
          }}
        >
          <div className="gesture-modal">
            <div className="modal-header">
              <h2>Ganti Password Admin</h2>
              <button className="close-modal" onClick={closePasswordModal}>
                ×
              </button>
            </div>

            {passwordError && (
              <div className="form-feedback error">{passwordError}</div>
            )}
            {passwordSuccess && (
              <div className="form-feedback success">{passwordSuccess}</div>
            )}

            <div className="form-group">
              <label>Password Saat Ini</label>
              <div className="password-input-wrapper">
                <input
                  type={showCurrentPassword ? "text" : "password"}
                  placeholder="Masukkan password saat ini"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                  disabled={passwordLoading}
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowCurrentPassword((prev) => !prev)}
                  aria-label={showCurrentPassword ? "Sembunyikan password saat ini" : "Tampilkan password saat ini"}
                  tabIndex={-1}
                >
                  {showCurrentPassword ? <EyeOffIcon size={17} /> : <EyeIcon size={17} />}
                </button>
              </div>
            </div>

            <div className="form-group">
              <label>Password Baru</label>
              <div className="password-input-wrapper">
                <input
                  type={showNewPassword ? "text" : "password"}
                  placeholder="Minimal 6 karakter"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  disabled={passwordLoading}
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowNewPassword((prev) => !prev)}
                  aria-label={showNewPassword ? "Sembunyikan password baru" : "Tampilkan password baru"}
                  tabIndex={-1}
                >
                  {showNewPassword ? <EyeOffIcon size={17} /> : <EyeIcon size={17} />}
                </button>
              </div>
            </div>

            <div className="form-group">
              <label>Konfirmasi Password Baru</label>
              <div className="password-input-wrapper">
                <input
                  type={showConfirmPassword ? "text" : "password"}
                  placeholder="Ulangi password baru"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  onKeyDown={(e) => e.key === "Enter" && handleChangePassword()}
                  disabled={passwordLoading}
                />
                <button
                  type="button"
                  className="password-toggle-btn"
                  onClick={() => setShowConfirmPassword((prev) => !prev)}
                  aria-label={showConfirmPassword ? "Sembunyikan konfirmasi password" : "Tampilkan konfirmasi password"}
                  tabIndex={-1}
                >
                  {showConfirmPassword ? <EyeOffIcon size={17} /> : <EyeIcon size={17} />}
                </button>
              </div>
            </div>

            <div className="modal-actions">
              <button
                className="cancel-button"
                onClick={closePasswordModal}
                disabled={passwordLoading}
              >
                Batal
              </button>
              <button
                className="save-button"
                onClick={handleChangePassword}
                disabled={passwordLoading}
              >
                {passwordLoading ? "Menyimpan..." : "Simpan Password"}
              </button>
            </div>
          </div>
        </div>
      )}

      {showLogoutModal && (
        <div
          className="modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) setShowLogoutModal(false);
          }}
        >
          <div className="logout-modal">
            <div className="logout-icon-wrap">
              <LogoutIcon size={26} />
            </div>
            <h3>Konfirmasi Keluar</h3>
            <p>Apakah Anda yakin ingin keluar dari sesi Dashboard Admin BridgeCom?</p>
            <div className="logout-actions">
              <button
                className="logout-cancel-btn"
                onClick={() => setShowLogoutModal(false)}
              >
                Batal
              </button>
              <button
                className="logout-confirm-btn"
                onClick={() => {
                  setShowLogoutModal(false);
                  onLogout?.();
                }}
              >
                Ya, Keluar
              </button>
            </div>
          </div>
        </div>
      )}

      {showGestureModal && (
        <div
          className="modal-overlay"
          onClick={(e) => {
            if (e.target === e.currentTarget) closeGestureModal();
          }}
        >
          <div className="gesture-modal">
            <div className="modal-header">
              <h2>{editingGesture ? "Edit Gesture" : "Tambah Gesture"}</h2>
              <button className="close-modal" onClick={closeGestureModal}>
                ×
              </button>
            </div>

            <div className="form-group">
              <label>Nama Gesture</label>
              <input
                type="text"
                placeholder="Contoh: Terima kasih"
                value={gestureName}
                onChange={(e) => setGestureName(e.target.value)}
              />
            </div>

            <div className="form-group">
              <label>
                {editingGesture ? "Ganti Video Gesture (Opsional)" : "Video Gesture"}
              </label>
              <input
                type="file"
                accept="video/mp4,video/webm,video/quicktime,video/x-msvideo"
                onChange={(e) => setGestureVideo(e.target.files[0])}
              />
              {editingGesture && editingGesture.video_filename && (
                <video
                  className="current-video"
                  controls
                  preload="metadata"
                  src={`/api/gesture-videos/${editingGesture.video_filename}`}
                />
              )}
            </div>

            <div className="modal-actions">
              <button className="cancel-button" onClick={closeGestureModal}>
                Batal
              </button>
              <button
                className="save-button"
                onClick={handleSaveGesture}
                disabled={gestureLoading}
              >
                {gestureLoading
                  ? "Menyimpan..."
                  : editingGesture
                  ? "Simpan Perubahan"
                  : "Tambah Gesture"}
              </button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
