import { defineConfig } from 'vitest/config'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    host: '127.0.0.1',
    proxy: { '/api': process.env.VITE_BACKEND_TARGET || 'http://127.0.0.1:8000' },
  },
  test: { environment: 'jsdom' },
})
