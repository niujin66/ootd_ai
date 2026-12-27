import fs from "node:fs";
import path from "node:path";
import { defineConfig, type Plugin } from "vite";

const V5_FINAL_ASSETS_DIR = path.resolve(__dirname, "../outputs/fullbody-2dgs-v5-final");
const SHARED_V5_FINAL_ASSETS_DIR = path.resolve(__dirname, "../shared-models/fullbody-2dgs-v5-final");
const V5_ASSETS_DIR = path.resolve(__dirname, "../outputs/fullbody-2dgs-v5-head4k");
const V4_ASSETS_DIR = path.resolve(__dirname, "../outputs/fullbody-2dgs-v4");
const FALLBACK_DEMO_ASSETS_DIR = path.resolve(__dirname, "../outputs/fullbody-real-03-fixed");
const ANDROID_LOCAL_DEMO_DIR = path.resolve(__dirname, "../android/app/src/main/assets/local-demo");
const DEMO_ASSETS_DIR = fs.existsSync(path.join(V5_FINAL_ASSETS_DIR, "manifest.json"))
  ? V5_FINAL_ASSETS_DIR
  : fs.existsSync(path.join(SHARED_V5_FINAL_ASSETS_DIR, "manifest.json"))
    ? SHARED_V5_FINAL_ASSETS_DIR
    : fs.existsSync(path.join(V5_ASSETS_DIR, "manifest.json"))
      ? V5_ASSETS_DIR
      : fs.existsSync(path.join(V4_ASSETS_DIR, "manifest.json"))
        ? V4_ASSETS_DIR
        : fs.existsSync(path.join(FALLBACK_DEMO_ASSETS_DIR, "manifest.json"))
          ? FALLBACK_DEMO_ASSETS_DIR
          : ANDROID_LOCAL_DEMO_DIR;

function demoAssetsMiddleware(): Plugin {
  const mountHandler = (reqPath: string | undefined, res: import("node:http").ServerResponse, next: () => void) => {
    if (!reqPath || !reqPath.startsWith("/demo-assets/")) {
      next();
      return;
    }
    const rawRel = decodeURIComponent(reqPath.slice("/demo-assets/".length).split("?")[0]);
    const cleanRel = path.posix.normalize(rawRel).replace(/^(\.\.(\/|\\|$))+/, "");
    const absPath = path.resolve(DEMO_ASSETS_DIR, cleanRel);
    if (!absPath.startsWith(DEMO_ASSETS_DIR) || !fs.existsSync(absPath) || !fs.statSync(absPath).isFile()) {
      res.statusCode = 404;
      res.end("Not found");
      return;
    }
    const ext = path.extname(absPath).toLowerCase();
    const mime =
      ext === ".glb"
        ? "model/gltf-binary"
        : ext === ".json"
          ? "application/json; charset=utf-8"
          : ext === ".png"
            ? "image/png"
            : "application/octet-stream";
    res.setHeader("Content-Type", mime);
    res.setHeader("Cache-Control", "no-store");
    fs.createReadStream(absPath).pipe(res);
  };

  const rewriteShareRoute = (req: import("node:http").IncomingMessage) => {
    if (!req.url) return;
    const qIdx = req.url.indexOf("?");
    const pathname = qIdx >= 0 ? req.url.slice(0, qIdx) : req.url;
    if (/^\/share\/[A-Za-z0-9_-]+\/?$/.test(pathname)) {
      const query = qIdx >= 0 ? req.url.slice(qIdx) : "";
      req.url = `/index.html${query}`;
    }
  };

  return {
    name: "ootd-demo-assets",
    configureServer(server) {
      server.middlewares.use((req, res, next) => {
        rewriteShareRoute(req);
        mountHandler(req.url, res, next);
      });
    },
    configurePreviewServer(server) {
      server.middlewares.use((req, res, next) => {
        rewriteShareRoute(req);
        mountHandler(req.url, res, next);
      });
    },
  };
}

export default defineConfig({
  plugins: [demoAssetsMiddleware()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        rewrite: (p) => p.replace(/^\/api/, ""),
      },
    },
  },
});
