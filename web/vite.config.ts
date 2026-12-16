import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The FastAPI backend serves web/dist at "/" on the same origin as /api.
// In development, /api is proxied to the backend started with `launcher.py --no-window`.
export default defineConfig({
  plugins: [react()],
  base: '/',
  build: { outDir: 'dist', emptyOutDir: true, chunkSizeWarningLimit: 2000 },
  server: {
    proxy: {
      '/api': { target: 'http://127.0.0.1:8765', changeOrigin: true },
    },
  },
})
