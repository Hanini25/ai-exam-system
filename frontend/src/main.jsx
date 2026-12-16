import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import App from "./App";
import { ConfirmProvider, ToastProvider } from "./components/ui";
import { AuthProvider } from "./context/AuthContext";
import "@fontsource/atkinson-hyperlegible/400.css";
import "@fontsource/atkinson-hyperlegible/700.css";
import "@fontsource-variable/crimson-pro";
import "@fontsource-variable/caveat";
import "./styles.css";

// The copy running on the Mac (opened by IP address or localhost) gets its own home-screen name,
// so a phone can have both icons: "AI Exam" (online, Gemini) and "AI Exam Mac" (Ollama).
const ON_MAC = !/onrender\.com$/.test(window.location.hostname);
if (ON_MAC) {
  document.querySelector('meta[name="apple-mobile-web-app-title"]')?.setAttribute("content", "AI Exam Mac");
  document.title = "AI Exam Mac | PTLCNPC";
}

ReactDOM.createRoot(document.getElementById("root")).render(
  <React.StrictMode>
    <BrowserRouter>
      <ToastProvider>
        <ConfirmProvider>
          <AuthProvider>
            <App />
          </AuthProvider>
        </ConfirmProvider>
      </ToastProvider>
    </BrowserRouter>
  </React.StrictMode>
);
