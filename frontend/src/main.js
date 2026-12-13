import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import './style.css'
import { installGlobalErrorHandlers } from './resilience'

// 2026-12-08：不再全量引入 Element Plus。
// 组件由 unplugin-vue-components 按需自动引入（含样式），
// 语言包在 App.vue 里用 el-config-provider 挂上，避免全量注册。
const app = createApp(App)

// 全局错误兜底：组件崩溃 / 未捕获异常 / 未处理 Promise 拒绝都弹提示，页面不白屏
installGlobalErrorHandlers(app)

app.use(router).mount('#app')
