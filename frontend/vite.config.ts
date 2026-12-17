import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

export default defineConfig({
  plugins: [react()],
  server: {
    // In development, forward API calls to the backend. The browser then sees one
    // origin, exactly like nginx does it in Docker, so CORS never gets in the way.
    proxy: { "/api": "http://localhost:8000" },
  },
});
