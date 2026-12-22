import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode }) => {
  const target =
    loadEnv(mode, ".", "LABELFORGE_").LABELFORGE_API_TARGET ||
    "http://127.0.0.1:8000";
  return {
    publicDir: false,
    server: {
      proxy: { "/api": { target, changeOrigin: true } },
      fs: {
        deny: [
          ".env",
          ".env.*",
          "*.{crt,pem}",
          "**/.git/**",
          "**/data/private/**",
          "**/data/build/private/**",
          "**/public/vn-signs/**",
        ],
      },
    },
  };
});
