import { createApp } from 'vue'
import App from './App.vue'
import router from './router'

// 直接复用 legacy 的 4 个样式表 —— 这是「视觉保真」的关键：
// 不重写一套设计，而是把原样式原样搬过来，Vue 只负责把 DOM 换成响应式渲染。
import './css/base.css'
import './css/layout.css'
import './css/components.css'
import './css/responsive.css'

createApp(App).use(router).mount('#app')
