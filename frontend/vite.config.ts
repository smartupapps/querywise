import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// In Docker Compose the API is reachable as http://api:8000; on a laptop without Docker, localhost.
const api = process.env.API_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": api } },
});
