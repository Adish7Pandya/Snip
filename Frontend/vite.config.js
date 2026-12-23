import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/auth": "http://localhost:8000",
      "/admin": "http://localhost:8000",
      "/invites": "http://localhost:8000",
      "/workspaces": "http://localhost:8000",
      "/links": "http://localhost:8000",
      "/shared-with-me": "http://localhost:8000",
      "/reports": "http://localhost:8000",
      "/notifications": "http://localhost:8000",
      "/people": "http://localhost:8000",
    },
  },
});
