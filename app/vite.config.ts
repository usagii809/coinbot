import { execSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import { VitePWA } from "vite-plugin-pwa";

// 버전: package.json의 version 그대로 (README "업데이트 내역" 번호와 같게)
const pkg = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8")) as { version: string };
const version = `v${pkg.version}`;
const sha = (process.env.GITHUB_SHA || (() => {
  try { return execSync("git rev-parse HEAD", { stdio: ["ignore", "pipe", "ignore"] }).toString().trim(); } catch { return "local"; }
})()).slice(0, 7);
const builtAt = new Date();

/** 배포 결과에 version.json을 넣어요 */
const versionFile = (): Plugin => ({
  name: "version-file",
  apply: "build",
  writeBundle(opts) {
    writeFileSync(resolve(opts.dir || "dist", "version.json"), JSON.stringify({ version, sha, builtAt: builtAt.getTime() }));
  }
});

// GitHub Pages 하위 경로(/저장소이름/)에서도 동작하도록 상대 경로로 빌드
export default defineConfig({
  base: "./",
  define: {
    __APP_VERSION__: JSON.stringify(version),
    __APP_SHA__: JSON.stringify(sha),
    __APP_BUILT_AT__: JSON.stringify(builtAt.getTime())
  },
  plugins: [
    react(),
    versionFile(),
    VitePWA({
      registerType: "autoUpdate",
      includeAssets: ["apple-touch-icon.png"],
      manifest: {
        name: "코인봇",
        short_name: "코인봇",
        description: "업비트 BTC 자동매매 봇 현황",
        lang: "ko",
        start_url: "./",
        scope: "./",
        display: "standalone",
        background_color: "#F2F4F6",
        theme_color: "#F2F4F6",
        icons: [
          { src: "icon-192.png", sizes: "192x192", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png" },
          { src: "icon-512.png", sizes: "512x512", type: "image/png", purpose: "maskable" }
        ]
      },
      workbox: {
        // 앱 화면은 오프라인에서도 뜨게, 데이터(Firebase)는 항상 네트워크로
        globPatterns: ["**/*.{js,css,html,png,svg}"],
        navigateFallback: "index.html"
      }
    })
  ],
  build: {
    chunkSizeWarningLimit: 800,
    rollupOptions: {
      output: {
        manualChunks: {
          firebase: ["firebase/app", "firebase/auth", "firebase/firestore"],
          react: ["react", "react-dom"]
        }
      }
    }
  },
  test: {
    include: ["src/**/*.test.ts"]
  }
});
