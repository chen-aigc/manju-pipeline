<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from './api'

const route = useRoute()
const router = useRouter()

// 导航顺序与 legacy 完全一致（用户已经习惯，不重新排）
const NAV = [
  ['/', '首页'], ['/job', '进度'], ['/chapter', '成片'], ['/memory', '记忆'],
  ['/logs', '日志'], ['/monitor', '实时监控'], ['/usage', '用量'], ['/ext3d', '3D 场景'],
  ['/radio', '电台'], ['/assets', '素材'], ['/versions', '版本'], ['/snapshots', '快照'],
  ['/resources', '资源'], ['/trash', '回收站'], ['/story', '剧情状态'],
  ['/audit', '质量审核'], ['/settings', '设置'],
]

const userName = ref('')
const dark = ref(false)
const authEnabled = ref(false)
const showLogin = ref(false)
const loginUser = ref('admin')
const loginPass = ref('')
const loginErr = ref('')

const active = computed(() => route.path)

async function init() {
  // 主题：沿用 legacy 的 localStorage 键名，切换时两个前端表现一致
  const t = localStorage.getItem('manju-theme')
  dark.value = t === 'dark'
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'

  try {
    const s = await api.authStatus()
    authEnabled.value = !!s.enabled
    localStorage.setItem('manju_auth_enabled', s.enabled ? '1' : '0')
    if (s.enabled && !localStorage.getItem('manju_token')) showLogin.value = true
    if (localStorage.getItem('manju_token')) {
      const me = await api.me().catch(() => null)
      userName.value = (me && me.name) || (me && me.user) || ''
    }
  } catch (e) {
    /* 后端没起也不该白屏 */
  }
}

function toggleTheme() {
  dark.value = !dark.value
  document.documentElement.dataset.theme = dark.value ? 'dark' : 'light'
  localStorage.setItem('manju-theme', dark.value ? 'dark' : 'light')
}

async function doLogin() {
  loginErr.value = ''
  try {
    const d = await api.login(loginUser.value, loginPass.value)
    localStorage.setItem('manju_token', d.token || '')
    showLogin.value = false
    userName.value = (d.user && (d.user.name || d.user.user)) || ''
  } catch (e) {
    loginErr.value = e.message
  }
}

async function doLogout() {
  await api.logout().catch(() => null)
  localStorage.removeItem('manju_token')
  showLogin.value = authEnabled.value
  userName.value = ''
}

onMounted(init)
</script>

<template>
  <div class="wrap">
    <header>
      <h1>🎬 漫剧工厂</h1>
      <nav>
        <button
          v-for="[path, label] in NAV"
          :key="path"
          :class="{ on: active === path }"
          @click="router.push(path)"
        >
          {{ label }}
        </button>
        <span class="muted" style="margin-left: 10px; font-size: 13px">{{ userName }}</span>
        <button v-if="authEnabled" class="icon" title="退出登录" @click="doLogout">🚪</button>
        <button class="icon" title="切换深色/浅色" @click="toggleTheme">🌙</button>
      </nav>
    </header>

    <router-view />

    <div
      v-if="showLogin"
      style="display:flex;position:fixed;inset:0;background:rgba(0,0,0,.55);z-index:9999;align-items:center;justify-content:center"
    >
      <div class="panel" style="width:340px;padding:26px">
        <h2 style="margin-top:0">登录</h2>
        <div style="margin-bottom:12px">
          <label>用户名</label>
          <input v-model="loginUser" style="width:100%" autocomplete="username">
        </div>
        <div style="margin-bottom:16px">
          <label>密码</label>
          <input v-model="loginPass" type="password" style="width:100%" autocomplete="current-password">
        </div>
        <div style="color:#e5484d;font-size:13px;min-height:20px">{{ loginErr }}</div>
        <button style="width:100%" @click="doLogin">登录</button>
        <p class="muted" style="font-size:11px;margin-top:12px">
          首次运行请查看启动时的控制台输出，里面有默认管理员密码。
        </p>
      </div>
    </div>
  </div>
</template>
