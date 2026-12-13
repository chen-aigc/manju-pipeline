// 前端容灾：全局错误兜底、401 登出、网络状态提示、轮询（自动暂停/清理）。
//
// 为什么集中放这里：
//   这些是「每个页面都要有、但写进每个页面必然漏」的东西。集中成一个模块，
//   页面只管业务；容灾行为统一，改一处全站生效。
//
// 边界：只处理「前端能兜住」的问题 —— 组件崩溃不让整页白、token 过期引导重登、
// 网络断了给出明确提示、轮询别把后台打爆。后端可用性不归这里管。

import { ElMessage } from 'element-plus'
import { onMounted, onUnmounted } from 'vue'

/** 全局错误兜底：组件渲染/生命周期抛错、未捕获异常、未处理的 Promise 拒绝。 */
export function installGlobalErrorHandlers(app) {
  // 组件内抛错：Vue 会调用这个钩子；不打日志就只剩「白屏」
  app.config.errorHandler = (err, _instance, info) => {
    console.error('[前端] 组件错误', info, err)
    ElMessage.error('页面出错：' + short(err) + '（可刷新重试）')
  }

  // 非 Vue 的异常（第三方脚本、事件回调里漏 catch 的）
  window.addEventListener('error', (ev) => {
    console.error('[前端] 未捕获错误', ev.error || ev.message)
    // 资源加载失败（img/script）不弹窗，否则图片一挂就满屏提示
    if (ev.target && ev.target !== window && ev.target.tagName) return
    ElMessage.error('页面出错：' + short(ev.error || ev.message))
  })

  // Promise 里没 catch 的（最常见的「静默失败」来源）
  window.addEventListener('unhandledrejection', (ev) => {
    const reason = ev.reason
    console.error('[前端] 未处理 Promise 拒绝', reason)
    ElMessage.error('请求失败：' + short(reason) + '（可刷新重试）')
  })
}

/** 401 / 离线 / 恢复：需要 router 才能跳登录，所以在 App 挂载时调用。 */
export function installNetworkWatchers(router) {
  // token 过期：api.js 收到 401 时发这个事件，这里负责清 token + 跳登录
  window.addEventListener('manju:unauthorized', () => {
    localStorage.removeItem('manju_token')
    ElMessage.warning('登录已过期，请重新登录')
    const cur = router.currentRoute.value
    if (cur.name !== 'login') {
      router.push({ name: 'login', query: { redirect: cur.fullPath } })
    }
  })

  window.addEventListener('offline', () => {
    ElMessage.warning('网络已断开：页面还能看，操作会在恢复后重试')
  })
  window.addEventListener('online', () => {
    ElMessage.success('网络已恢复')
  })
}

/**
 * 轮询：每 interval 毫秒跑一次 fn，页面隐藏时暂停、组件卸载时清理。
 *
 * 三个防呆（都是踩过的）：
 *   1. 上一次没跑完不叠加（running 锁）—— 慢接口 + 快轮询会把后端打爆
 *   2. document.hidden 时暂停 —— 后台标签页不该继续请求
 *   3. onUnmounted 清定时器 —— 切页面后旧请求继续发是内存/流量泄漏
 */
export function usePolling(fn, interval = 3000, options = {}) {
  const { immediate = true } = options
  let timer = null
  let running = false

  const tick = async () => {
    if (running || document.hidden) return
    running = true
    try {
      await fn()
    } catch (e) {
      // 轮询失败不弹窗（页面自己决定怎么展示错误），只留日志
      console.warn('[前端] 轮询失败', e)
    } finally {
      running = false
    }
  }

  const start = () => {
    if (timer) return
    timer = setInterval(tick, interval)
  }
  const stop = () => {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
  }
  const onVisibility = () => {
    if (document.hidden) stop()
    else {
      tick()
      start()
    }
  }

  onMounted(() => {
    if (immediate) tick()
    start()
    document.addEventListener('visibilitychange', onVisibility)
  })
  onUnmounted(() => {
    stop()
    document.removeEventListener('visibilitychange', onVisibility)
  })

  return { refresh: tick, stop, start }
}

function short(err) {
  const msg = (err && (err.message || err.detail)) || String(err || '未知错误')
  return msg.length > 120 ? msg.slice(0, 120) + '…' : msg
}
