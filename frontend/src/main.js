import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import App from './App.vue'
import router from './router'
import './style.css'

// 为什么这里注入 Element Plus 而不是按需引入：
// 这是「渐进式迁移」的第一版，先求能跑、能演示；体积问题等页面稳定后再做按需。
createApp(App)
  .use(ElementPlus, { locale: zhCn })
  .use(router)
  .mount('#app')
