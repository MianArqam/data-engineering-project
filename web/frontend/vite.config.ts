import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

/**
 * Proxy API calls during `npm run dev`.
 * Override with `.env.development` (ignored by git via parent rules if you add locally):
 *
 *    API_PROXY_TARGET=http://127.0.0.1:8080
 */
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const target = env.API_PROXY_TARGET ?? "http://127.0.0.1:8000";

  return {
    base: "/ui/",
    plugins: [react()],
    server: {
      proxy: {
        "/api": {
          target,
          changeOrigin: true,
        },
        "/openapi.json": {
          target,
          changeOrigin: true,
        },
      },
    },
  };
});
