<script setup>
// 资源（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-resources">
    <div class="panel">
      <h2>资源管理</h2>
      <div class="row">
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnResScan">重新扫描</button>
        </div>
        <div style="margin-left:auto;display:flex;align-items:flex-end;gap:8px;">
          <span class="muted" style="font-size:12px">清理等级</span>
          <select id="resSafety">
            <option value="safe">safe（临时文件/空目录）</option>
            <option value="normal" selected>normal（+旧日志/废测试项目）</option>
            <option value="aggressive">aggressive（+旧变体/旧快照）</option>
          </select>
          <button class="ghost" id="btnResPreview">预览</button>
          <button id="btnResClean" style="background:#e5484d;color:#fff">清理</button>
        </div>
      </div>
      <p class="muted" id="resMeta">扫描中...</p>
    </div>

    <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px">
      <div class="panel">
        <h3 style="margin-top:0">可清理项</h3>
        <p class="muted" id="resCleanMeta"></p>
        <div class="scroll-box" style="max-height:360px;overflow:auto">
          <table class="tbl"><thead>
            <tr><th>类型</th><th>路径</th><th>大小</th><th>说明</th></tr>
          </thead><tbody id="resCleanBody"></tbody></table>
        </div>
      </div>
      <div class="panel">
        <h3 style="margin-top:0">目录占用</h3>
        <div class="scroll-box" style="max-height:400px;overflow:auto">
          <table class="tbl"><thead>
            <tr><th>目录</th><th>大小</th><th>空闲天数</th></tr>
          </thead><tbody id="resDirBody"></tbody></table>
        </div>
      </div>
    </div>

    <div class="panel">
      <h3>清理策略</h3>
      <div class="row" id="resPolicyRow"></div>
    </div>
  </section>
</template>
