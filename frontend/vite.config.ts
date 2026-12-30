import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    // The browser talks to one address; Vite passes /api on to FastAPI.
    proxy: Object.fromEntries(
      ['/api', '/agent/v1'].map((path) => [path, process.env.API_URL ?? 'http://localhost:8000']),
    ),
  },
  test: { environment: 'jsdom', setupFiles: './src/test-setup.ts', include: ['src/**/*.test.{ts,tsx}'] },
})
