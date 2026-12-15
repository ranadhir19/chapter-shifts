import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In production the FastAPI service serves this build and the GraphQL
// endpoint lives on the same origin. In dev, proxy /graphql to the
// backend on 8791.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/graphql": "http://127.0.0.1:8791",
    },
  },
});
