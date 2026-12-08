<script setup>
// 插件页：各类实现的接口规范校验（不合规会标红）。
// 数据来自 /api/plugins。
// 用途：新增一个 provider 后先看这页，省得跑到那一步才炸。

import { ref, onMounted, computed } from 'vue'
import { api } from '../api'

const data = ref(null)
const loading = ref(false)
const err = ref('')

async function load() {
  loading.value = true
  err.value = ''
  try {
    data.value = await api.plugins()
  } catch (e) {
    err.value = e.message
  } finally {
    loading.value = false
  }
}

// 每类实现单独统计 total / bad：坏掉的实现要看得出是「哪一类里哪个」，
// 只给一个总数的话排查还得自己翻。
const kinds = computed(() => {
  const k = (data.value && data.value.kinds) || {}
  return Object.entries(k).map(([kind, list]) => ({
    kind,
    list: list || [],
    total: (list || []).length,
    bad: (list || []).filter((x) => !x.ok).length,
  }))
})

const totalCount = computed(() => kinds.value.reduce((a, k) => a + k.total, 0))

onMounted(load)
</script>

<template>
  <div>
    <el-alert v-if="err" :title="err" show-icon type="error" :closable="false" style="margin-bottom: 14px" />

    <div class="card">
      <h3 class="section-title">插件接口规范校验</h3>
      <div class="toolbar">
        <el-button type="primary" :loading="loading" @click="load">重新校验</el-button>
        <span class="muted">{{ kinds.length }} 类 / {{ totalCount }} 个实现</span>
      </div>
      <p class="muted">
        校验的是「每个实现是否满足它那一类的接口约定」：方法齐不齐、返回值结构对不对。
        这里红了说明某个 provider 接坏了，跑管线到那一步才会炸。
      </p>
    </div>

    <div v-for="k in kinds" :key="k.kind" class="card">
      <h3 class="section-title">
        {{ k.kind }}（{{ k.total }}）
        <el-tag v-if="k.bad" type="danger" size="small" style="margin-left: 8px">{{ k.bad }} 个不合规</el-tag>
      </h3>
      <div class="plug-row">
        <el-tag v-for="p in k.list" :key="p.name" :type="p.ok ? 'success' : 'danger'" size="small"
                style="margin: 0 6px 6px 0">
          {{ p.name }}<template v-if="!p.ok"> ✗</template>
        </el-tag>
      </div>
    </div>
  </div>
</template>
