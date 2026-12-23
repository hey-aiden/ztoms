import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  base: "/ztoms/",
  plugins: [react()],
  server: {
    // Docker bind mounts don't emit fs events, so poll for HMR to work.
    watch: { usePolling: true },
    // 允许通过域名/反向代理访问（Vite 默认只允许 localhost）。
    // demo 用 true 放行所有 Host；生产可收紧为具体域名，如 ["hey-aiden.top", "www.hey-aiden.top"]
    allowedHosts: true,
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/setupTests.ts",
  },
});
