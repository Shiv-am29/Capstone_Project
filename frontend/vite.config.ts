import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// FastAPI serves the API at http://127.0.0.1:8001 (override with API_PROXY_TARGET). The
// browser asks the Vite origin for /auth, /devices and /analytics and Vite forwards the
// request, so the browser needs no CORS permission in development. The backend still
// allows http://localhost:5173 and http://127.0.0.1:5173 for direct calls (VITE_API_BASE_URL).
const api = { target: process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:8001', changeOrigin: true }
const proxy = { '/auth': api, '/devices': api, '/analytics': api }

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { proxy },
  preview: { proxy },
})
