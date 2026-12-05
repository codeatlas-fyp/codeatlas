import { defineConfig } from "vite";

export default defineConfig(({ command }) => ({
  // Built assets are served by FastAPI from /static/application/. The dev server
  // serves from / so /app/... routes reach the SPA.
  base: command === "build" ? "/static/application/" : "/",
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
  build: {
    // Never inline fonts as data: URIs; the backend CSP allows font-src 'self' only.
    assetsInlineLimit: (file: string) => (file.endsWith(".woff2") ? false : undefined),
  },
}));
