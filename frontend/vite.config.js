import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import AutoImport from 'unplugin-auto-import/vite'
import Components from 'unplugin-vue-components/vite'
import { ElementPlusResolver } from 'unplugin-vue-components/resolvers'

// 构建产物直接落进 FastAPI 的 static 目录，所以 base 用相对路径，
// 这样挂在 /vue/ 下也能直接打开（不用改 nginx）。
//
// 2026-12-08：Element Plus 改成 **按需引入**（unplugin-*）。
// 全量引入时 JS 1.1 MB（gzip 378 KB）、CSS 365 KB（gzip 49 KB）。
export default defineConfig({
  plugins: [
    vue(),
    AutoImport({ resolvers: [ElementPlusResolver()], dts: false }),
    Components({ resolvers: [ElementPlusResolver()], dts: false }),
  ],
  base: './',
  build: {
    outDir: '../src/manju/web/static/vue',
    emptyOutDir: true,
    chunkSizeWarningLimit: 800,
    rollupOptions: {
      output: {
        // 只把 vue 运行时拆出来；
        // 不把 element-plus 写进 manualChunks —— 那样会把整包打进来，抵消 tree-shaking
        manualChunks: { vue: ['vue', 'vue-router'] },
      },
    },
  },
  server: {
    port: 5173,
    proxy: {
      // 开发时直接代理到本地管线的 FastAPI
      '/api': { target: 'http://127.0.0.1:8501', changeOrigin: true },
      '/media': { target: 'http://127.0.0.1:8501', changeOrigin: true },
      '/thumb': { target: 'http://127.0.0.1:8501', changeOrigin: true },
    },
  },
})
