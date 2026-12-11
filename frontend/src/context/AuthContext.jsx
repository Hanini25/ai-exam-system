import { createContext, useContext, useEffect, useState } from "react";
import api from "../api/client";

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(() => {
    try {
      const u = JSON.parse(localStorage.getItem("aes_user"));
      // ignore anything that is not a user saved by this app
      return u && typeof u.name === "string" && ["admin", "faculty", "reviewer", "student"].includes(u.role) ? u : null;
    } catch {
      return null;
    }
  });
  const [checking, setChecking] = useState(!!localStorage.getItem("aes_token"));

  // Confirm the stored token is still valid when the app loads.
  useEffect(() => {
    if (!localStorage.getItem("aes_token")) return;
    api
      .get("/auth/me")
      .then((r) => {
        setUser(r.data);
        localStorage.setItem("aes_user", JSON.stringify(r.data));
      })
      .catch(() => setUser(null))
      .finally(() => setChecking(false));
  }, []);

  async function login(email, password) {
    const r = await api.post("/auth/login", { email, password });
    localStorage.setItem("aes_token", r.data.access_token);
    localStorage.setItem("aes_user", JSON.stringify(r.data.user));
    setUser(r.data.user);
    return r.data.user;
  }

  async function logout() {
    try {
      await api.post("/auth/logout");
    } catch {
      /* ignore */
    }
    localStorage.removeItem("aes_token");
    localStorage.removeItem("aes_user");
    setUser(null);
  }

  return <AuthContext.Provider value={{ user, login, logout, checking }}>{children}</AuthContext.Provider>;
}

export const useAuth = () => useContext(AuthContext);
