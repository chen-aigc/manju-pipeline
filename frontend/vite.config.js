import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 构建产物直接落进 FastAPI 的 static 目录，所以 base 用相对路径，
// 这样挂在 /vue/ 下也能直接打开（不用改 nginx）。
export default defineConfig({
  plugins: [vue()],
  base: './',
  build: {
    outDir: '../src/manju/web/static/vue',
    emptyOutDir: true,
    chunkSizeWarningLimit: 1500,
  },
  server: {
    port: 5173,
    proxy: {
      // 开发时直接代理到本地管线的 FastAPI
      '/api': { target: 'http://127.0.0.1:8501', changeOrigin: true },
      '/media': { target: 'http://127.0.0.1:8501', changeOrigin: true },
    },
  },
})
