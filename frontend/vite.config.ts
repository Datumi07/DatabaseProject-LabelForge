import { defineConfig, loadEnv } from "vite";

export default defineConfig(({ mode, command }) => {
  const demo = mode === "demo" && command === "serve";
  const target =
    loadEnv(mode, ".", "LABELFORGE_").LABELFORGE_API_TARGET ||
    "http://127.0.0.1:8000";
  return {
    publicDir: demo ? "public" : false,
    server: {
      proxy: demo ? undefined : { "/api": { target, changeOrigin: true } },
      fs: {
        deny: [
          ".env",
          ".env.*",
          "*.{crt,pem}",
          "**/.git/**",
          "**/data/private/**",
          "**/data/build/private/**",
          ...(demo ? [] : ["**/public/vn-signs/**"]),
        ],
      },
    },
    plugins: demo
      ? [
          {
            name: "isolated-demo",
            transformIndexHtml: {
              order: "pre",
              handler: (html: string) =>
                html.replace("/src/live.tsx", "/src/main.tsx"),
            },
          },
        ]
      : [],
  };
});
