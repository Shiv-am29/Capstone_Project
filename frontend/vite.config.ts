import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// FastAPI serves the data at http://127.0.0.1:8000. The browser asks the Vite origin
// for /devices and /analytics and Vite forwards the request, so no CORS setup is needed.
const api = { target: 'http://127.0.0.1:8000', changeOrigin: true }
const proxy = { '/devices': api, '/analytics': api }

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
})
