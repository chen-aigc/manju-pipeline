import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './style.css'

// 2026-12-08：不再全量引入 Element Plus。
// 组件由 unplugin-vue-components 按需自动引入（含样式），
// 语言包在 App.vue 里用 el-config-provider 挂上，避免全量注册。
createApp(App).use(router).mount('#app')
