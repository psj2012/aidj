import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';

// 纯前端：只负责把 React 打进 dist/，不碰 Tauri / Rust。
// 连接参数通过 URL 传入：?ws=ws://127.0.0.1:8765&token=xxx
export default defineConfig({
  plugins: [react()],
  server: {
    // 默认 host（localhost）+ 固定 5173：Tauri 壳的 devUrl 指向 http://localhost:5173
    port: 5173,
    strictPort: true,
  },
  build: {
    outDir: 'dist',
    sourcemap: false,
    target: 'es2020',
  },
});
