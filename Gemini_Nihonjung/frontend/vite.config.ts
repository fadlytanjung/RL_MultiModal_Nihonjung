import { readFileSync } from "node:fs";
import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

const pkg = JSON.parse(
  readFileSync(new URL("./package.json", import.meta.url), "utf8"),
) as { version: string };

// Dev port is per-checkpoint (Gemini 5173 / Astra 5174) so both run side by side.
const DEFAULT_DEV_PORT = 5173;

export default defineConfig(({ mode }) => {
  const port = Number(loadEnv(mode, process.cwd(), "").VITE_DEV_PORT || DEFAULT_DEV_PORT);
  return {
    define: {
      __APP_VERSION__: JSON.stringify(pkg.version),
    },
    // Static assets (favicon, logo, PWA icons + manifest) served from the project root.
    publicDir: "static",
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) },
      // One React instance — separate vendor chunks otherwise break useQuery/useState (reading 'next').
      dedupe: ["react", "react-dom"],
    },
    optimizeDeps: {
      include: ["react", "react-dom", "@tanstack/react-query"],
    },
    server: { port, strictPort: true },
    preview: { port: port + 1000, strictPort: true },
    build: {
      rollupOptions: {
        output: {
          manualChunks(id) {
            if (!id.includes("node_modules")) return;
            // Keep React Query with React so lazy chunks never call hooks on a stale React copy.
            if (
              id.includes("/react-dom/")
              || id.includes("/react/")
              || id.includes("@tanstack/react-query")
              || id.includes("@tanstack/query-core")
            ) {
              return "vendor-react";
            }
            if (id.includes("/react-router")) return "vendor-router";
            if (id.includes("/motion/")) return "vendor-motion";
            if (id.includes("/hanzi-writer")) return "vendor-kanji";
            if (id.includes("/wanakana/")) return "vendor-srs";
          },
        },
      },
    },
  };
});
