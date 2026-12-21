import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { defineConfig } from 'vite'

// Built files go where Lulu's Python server serves them from.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  build: { outDir: '../lulu/webdist', emptyOutDir: true },
  server: { proxy: { '/api': 'http://127.0.0.1:8765' } },
})
// Cups_Y1106
