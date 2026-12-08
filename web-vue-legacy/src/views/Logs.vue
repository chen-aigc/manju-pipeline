<script setup>
// 日志（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-logs">
    <div class="panel">
      <h2>运行日志</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="logProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="logChapter"></select>
        </div>
        <div style="flex:0 0 140px">
          <label>状态</label>
          <select id="logStatus">
            <option value="">全部</option>
            <option value="ok">成功</option>
            <option value="degraded">降级</option>
            <option value="failed">失败</option>
          </select>
        </div>
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button class="ghost" id="btnLogReload">刷新</button>
          <button class="ghost" id="btnLogAuto">自动刷新：关</button>
        </div>
      </div>
      <p class="muted" id="logMeta"></p>
      <div class="scroll-box" style="max-height:520px; overflow:auto; margin-top:10px;">
        <table class="tbl"><thead>
          <tr><th>时间</th><th>阶段</th><th>镜头</th><th>平台</th>
              <th>状态</th><th>耗时</th><th>成本</th><th>说明</th></tr>
        </thead><tbody id="logBody"></tbody></table>
      </div>
    </div>
  </section>
</template>
