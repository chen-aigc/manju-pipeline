import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'

// 独立工程：产物单独放 dist-legacy/，先不接管 /static/app。
// 为什么单独目录：验证「保真 Vue 版」没问题之前，旧前端（27 模块原生 JS）继续当默认入口，
// 出问题可以一条命令切回去。
export default defineConfig({
  plugins: [vue()],
  base: './',
  build: {
    outDir: 'dist-legacy',
    emptyOutDir: true,
  },
  server: {
    port: 5180,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8501', changeOrigin: true },
      '/media': { target: 'http://127.0.0.1:8501', changeOrigin: true },
      '/thumb': { target: 'http://127.0.0.1:8501', changeOrigin: true },
    },
  },
})
