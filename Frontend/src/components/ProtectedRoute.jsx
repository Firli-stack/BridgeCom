import { Navigate } from "react-router-dom";

function isTokenValid(token) {
  if (!token) return false;
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return false;
    const base64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const payload = JSON.parse(atob(base64));
    if (payload.exp && Date.now() >= payload.exp * 1000) {
      return false;
    }
    return true;
  } catch {
    return false;
  }
}

export function ProtectedRoute({ children }) {
  const token = localStorage.getItem("admin_token");

  if (!isTokenValid(token)) {
    localStorage.removeItem("admin_token");
    return <Navigate to="/login" replace />;
  }

  return children;
}
