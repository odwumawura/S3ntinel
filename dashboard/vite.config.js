import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: {
    rollupOptions: {
      output: {
        // UI-3: stable vendor chunks (cached across deploys); the views
        // themselves split via React.lazy in src/App.jsx.
        codeSplitting: {
          groups: [
            { name: 'vendor', test: /node_modules[\\/](react|react-dom)[\\/]/ },
            { name: 'icons', test: /node_modules[\\/]lucide-react[\\/]/ },
          ],
        },
      },
    },
  },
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
