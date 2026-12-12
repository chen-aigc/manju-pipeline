<script setup>
// 登录页：用户名+密码换 token，存 localStorage 给路由守卫和 axios 拦截器用。
// 后端 /api/auth/login 收 {username, password}（不是只收 password）。
// 未开鉴权时不强制跳走：留一个「直接进入」按钮，单机自用不被踢出。

import { ref, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { api } from '../api'

const route = useRoute()
const router = useRouter()

const username = ref('admin')
const password = ref('')
const loading = ref(false)
const authEnabled = ref(false)
const hasUsers = ref(true)

onMounted(async () => {
  try {
    const s = await api.authStatus()
    authEnabled.value = !!s.enabled
    hasUsers.value = s.has_users !== false
    // 缓存给路由守卫用（避免每次跳转都请求）
    localStorage.setItem('manju_auth_enabled', s.enabled ? '1' : '0')
    // 后端没开鉴权时不强制跳走：保留登录页并给一个「直接进入」按钮，
    // 单机自用场景下不会被踢出，页面也能截图演示
  } catch (e) {
    ElMessage.error(e.message)
  }
})


function goHome() {
  router.replace('/')
}

async function submit() {
  if (!password.value) {
    ElMessage.warning('请输入密码')
    return
  }
  loading.value = true
  try {
    const d = await api.login(username.value, password.value)
    localStorage.setItem('manju_token', d.token || '')
    ElMessage.success('登录成功')
    const redirect = route.query.redirect || '/'
    router.replace(String(redirect))
  } catch (e) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-wrap">
    <div class="login-card">
      <div class="login-logo">🎬</div>
      <h2>漫剧工厂</h2>
      <p class="muted" style="margin-bottom: 18px">Vue 版管理台 · 登录</p>

      <el-alert
        v-if="!authEnabled"
        title="后端未开启鉴权，可直接进入"
        type="info"
        :closable="false"
        style="margin-bottom: 14px"
      />
      <el-alert
        v-if="authEnabled && !hasUsers"
        title="还没有用户：请先在旧版界面或命令行创建"
        type="warning"
        :closable="false"
        style="margin-bottom: 14px"
      />

      <el-form label-position="top" @submit.prevent>
        <el-form-item label="用户名">
          <el-input v-model="username" placeholder="admin" />
        </el-form-item>
        <el-form-item label="密码">
          <el-input v-model="password" type="password" show-password placeholder="密码" @keyup.enter="submit" />
        </el-form-item>
        <el-button type="primary" :loading="loading" style="width: 100%" @click="submit">登录</el-button>
        <el-button v-if="!authEnabled" style="width: 100%; margin: 10px 0 0" @click="goHome">
          未开启鉴权 · 直接进入
        </el-button>
      </el-form>

      <p class="muted" style="margin-top: 14px; font-size: 12px">
        鉴权状态：{{ authEnabled ? '已开启' : '未开启（单机自用默认关闭）' }}
      </p>
    </div>
  </div>
</template>
