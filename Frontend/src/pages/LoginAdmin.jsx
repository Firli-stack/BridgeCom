import { useState } from "react";
import { ArrowLeftIcon, LockIcon, UserIcon } from "../components/Icons";
import "../styles/LoginAdmin.css";

export function LoginAdmin({ onLogin, onBack }) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [shake, setShake] = useState(false);
  const [error, setError] = useState("");
  const [isLoading, setIsLoading] = useState(false);

  const handleLogin = async () => {
    setError("");

    if (!username || !password) {
      setShake(true);
      setError("Username dan password harus diisi!");
      setTimeout(() => setShake(false), 500);
      return;
    }

    setIsLoading(true);

    try {
      const response = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });

      const contentType = response.headers.get("content-type") || "";
      const isJson = contentType.includes("application/json");
      const data = isJson ? await response.json() : null;

      if (!response.ok) {
        if (response.status === 401 || response.status === 403) {
          setUsername("");
          setPassword("");
          throw new Error(data?.detail || "Username atau Password salah");
        }
        throw new Error(
          data?.detail || "Gagal terhubung ke server backend. Periksa layanan server."
        );
      }

      if (!data?.access_token) {
        throw new Error("Respons autentikasi tidak valid dari server.");
      }

      localStorage.setItem("admin_token", data.access_token);
      onLogin?.();
    } catch (err) {
      const isNetworkErr =
        err instanceof TypeError || err.message === "Failed to fetch";
      setError(
        isNetworkErr
          ? "Gagal terhubung ke server backend. Pastikan layanan aktif."
          : err.message
      );
      setShake(true);
      setTimeout(() => setShake(false), 500);
    } finally {
      setIsLoading(false);
    }
  };

  return (
    <div className="la-root">
      {onBack && (
        <button className="la-back-btn" onClick={onBack}>
          <ArrowLeftIcon size={18} />
          <span>Kembali</span>
        </button>
      )}

      <div className={`la-card ${shake ? "la-shake" : ""}`}>
        <div className="la-left">
          <img
            src="/assets/Bridge.png"
            alt="BridgeCom Logo"
            className="la-logo-img"
          />
        </div>
        <div className="la-right">
          <h2 className="la-title">Masuk Sebagai Admin</h2>

          {error && <div className="la-error">{error}</div>}

          <div className="la-input-wrap">
            <span className="la-input-icon">
              <UserIcon size={20} stroke="rgba(0,0,0,0.45)" />
            </span>
            <input
              className="la-input"
              type="text"
              placeholder="Username"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleLogin()}
              disabled={isLoading}
            />
          </div>

          <div className="la-input-wrap">
            <span className="la-input-icon">
              <LockIcon size={20} stroke="rgba(0,0,0,0.45)" />
            </span>
            <input
              className="la-input"
              type="password"
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleLogin()}
              disabled={isLoading}
            />
          </div>

          <button className="la-btn" onClick={handleLogin} disabled={isLoading}>
            {isLoading ? "Memproses..." : "Masuk"}
          </button>
        </div>
      </div>
    </div>
  );
}
