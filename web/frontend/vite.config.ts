import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  build: {
    // ECharts is most of the bundle (~300 KB gzipped in total). That's fine for a
    // two-page site, so raise the warning limit instead of splitting the code.
    chunkSizeWarningLimit: 1100,
  },
  server: {
    // In dev, the React app runs on :5173 and FastAPI on :8010.
    // Forward /api calls to FastAPI so the code can always use relative URLs.
    // In production FastAPI serves both, so no proxy is needed.
    proxy: {
      '/api': 'http://localhost:8010',
    },
  },
})
