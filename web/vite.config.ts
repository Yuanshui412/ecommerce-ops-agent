import path from "path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(import.meta.dirname, "./src"),
    },
  },
  server: {
    proxy: {
      "/ask": "http://127.0.0.1:8000",
      "/tickets": "http://127.0.0.1:8000",
      "/traces": "http://127.0.0.1:8000",
      "/analyses": "http://127.0.0.1:8000",
    },
  },
})
