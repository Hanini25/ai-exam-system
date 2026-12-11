import axios from "axios";

// Axios instance: adds the JWT token to every request and turns errors into readable messages.
const api = axios.create({ baseURL: "/api", timeout: 180000 });

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("aes_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

api.interceptors.response.use(
  (res) => res,
  (error) => {
    if (error.response?.status === 401 && !error.config.url.includes("/auth/login")) {
      localStorage.removeItem("aes_token");
      localStorage.removeItem("aes_user");
      if (!window.location.pathname.startsWith("/login")) window.location.href = "/login";
    }
    return Promise.reject(error);
  }
);

/** Human-readable error message from an Axios error (FastAPI returns {detail: ...}). */
export function errMsg(error) {
  const d = error?.response?.data?.detail;
  if (Array.isArray(d)) return d.map((x) => `${x.loc?.slice(-1)[0] ?? ""}: ${x.msg}`).join("; ");
  if (typeof d === "string") return d;
  if (error?.code === "ECONNABORTED") return "The request took too long. Please try again.";
  if (!error?.response) return "Cannot reach the server. Please make sure the app is running (Start Exam App).";
  return error?.message || "Something went wrong";
}

/** Download a protected file (auth header needed, so a normal link will not work). */
export async function downloadFile(url, fallbackName = "download", method = "get") {
  const res = await api.request({ url, method, responseType: "blob" });
  const cd = res.headers["content-disposition"] || "";
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
  const name = match ? decodeURIComponent(match[1]) : fallbackName;
  const href = URL.createObjectURL(res.data);
  const a = document.createElement("a");
  a.href = href;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(href), 2000);
}

/** Open a protected PDF in a new browser tab. */
export async function openPdf(url) {
  const win = window.open("", "_blank");
  const res = await api.get(url, { responseType: "blob" });
  const href = URL.createObjectURL(new Blob([res.data], { type: "application/pdf" }));
  if (win) win.location.href = href;
  else window.location.href = href;
}

export default api;
