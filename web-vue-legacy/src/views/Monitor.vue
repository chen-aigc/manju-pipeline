<script setup>
// 监控（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-monitor">
    <div class="panel">
      <h2>实时监控 <span class="muted" id="monitorClock"></span></h2>
      <div class="row">
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button class="ghost" id="btnMonitorToggle">开始轮询</button>
          <label style="display:flex;align-items:center;gap:6px;">
            <input type="checkbox" id="monitorAuto" checked> 自动刷新
          </label>
          <span class="muted">间隔</span>
          <select id="monitorInterval">
            <option value="1000">1 秒</option>
            <option value="2000" selected>2 秒</option>
            <option value="5000">5 秒</option>
          </select>
        </div>
      </div>
      <p class="muted" id="monitorMeta">点「开始轮询」后，这里会显示所有任务的实时进度。</p>
    </div>

    <!-- 告警条 -->
    <div id="monitorAlerts" style="display:none"></div>

    <!-- GPU + 成本 双栏 -->
    <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;margin-bottom:12px">
      <div class="panel">
        <h3 style="margin-top:0">🖥 GPU <span class="muted" id="gpuMeta" style="font-size:12px;font-weight:400"></span></h3>
        <div id="gpuBody" class="muted">加载中...</div>
      </div>
      <div class="panel">
        <h3 style="margin-top:0">💰 成本 <span class="muted" id="spendMeta" style="font-size:12px;font-weight:400"></span></h3>
        <div id="spendBody" class="muted">加载中...</div>
      </div>
    </div>

    <!-- 任务卡片列表 -->
    <div id="monitorJobs"></div>
  </section>
</template>
