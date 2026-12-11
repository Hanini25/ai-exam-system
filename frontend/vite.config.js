import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// During development every /api call is forwarded to the FastAPI server.
// host: true lets phones on the same Wi-Fi open the app (mobile app mode).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    host: true,
    proxy: { "/api": "http://localhost:8010" },
  },
});
