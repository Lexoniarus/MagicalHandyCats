import { defineConfig } from "vite";
export default defineConfig({
  base: "./",
  build: {
    target: "es2022",
    outDir: "dist",
    sourcemap: false,
    rollupOptions: { input: { main: "index.html", upgrade: "upgrade.html" } },
  },
  worker: { format: "es" },
});
