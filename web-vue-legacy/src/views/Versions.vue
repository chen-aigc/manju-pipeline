<script setup>
// 版本（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-versions">
    <div class="panel">
      <h2>版本管理</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="verProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="verChapter"></select>
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnVerReload">刷新</button>
          <button class="ghost" id="btnVerArchive">归档当前剧本</button>
        </div>
      </div>
      <p class="muted" id="verMeta"></p>
    </div>

    <div class="panel">
      <h3>剧本版本</h3>
      <div class="scroll-box" style="max-height:360px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>版本</th><th>原因</th><th>来源</th><th>大小</th><th>时间</th><th>操作</th></tr>
        </thead><tbody id="verBody"></tbody></table>
      </div>
    </div>

    <div class="panel">
      <h3>镜头版本</h3>
      <p class="muted" id="shotVerMeta"></p>
      <div class="row">
        <div style="flex:0 0 180px">
          <label>镜头</label>
          <input id="shotVerId" placeholder="shot_017">
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnShotVerLoad">查看版本</button>
        </div>
      </div>
      <div class="scroll-box" style="max-height:360px;overflow:auto;margin-top:10px">
        <table class="tbl"><thead>
          <tr><th>版本</th><th>种子</th><th>提供方</th><th>大小</th><th>时间</th><th>状态</th></tr>
        </thead><tbody id="shotVerBody"></tbody></table>
      </div>
    </div>
  </section>
</template>
