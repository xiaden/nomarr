import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { fileURLToPath, URL } from "node:url";
import { defineConfig } from "vitest/config";

// In development the API runs separately; NOMARR_API points the proxy at it.
const api = process.env.NOMARR_API ?? "http://127.0.0.1:8356";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { proxy: { "/api": api, "/info": api } },
  test: { environment: "jsdom", testTimeout: 30000, setupFiles: ["./src/test-setup.ts"] },
});
