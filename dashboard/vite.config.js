import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '0.0.0.0',
    port: 3000,
    allowedHosts: true,
    // Dev only: the dashboard calls relative /api/* (or $VITE_API_URL);
    // forward to the local Python engine so mode/status work in `npm run dev`.
    proxy: {
      '/api': 'http://localhost:8000',
    },
  },
})
