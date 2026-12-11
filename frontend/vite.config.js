import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// In development the dashboard runs on :5173 and forwards /api to the Python server (port 8000, or VITE_API_PORT when scripts/start.ps1 sets it).
export default defineConfig({
  plugins: [react()],
  server: { proxy: { '/api': `http://127.0.0.1:${process.env.VITE_API_PORT || 8000}` } },
})
