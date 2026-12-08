<script setup>
// 快照（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-snapshots">
    <div class="panel">
      <h2>项目快照</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="snapProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="snapChapter"></select>
        </div>
        <div style="flex:1">
          <label>快照名</label>
          <input id="snapName" placeholder="如：16镜出完">
        </div>
        <div style="flex:1">
          <label>备注</label>
          <input id="snapNote" placeholder="可选">
        </div>
        <div style="display:flex;align-items:flex-end;">
          <button id="btnSnapCreate">创建快照</button>
        </div>
      </div>
      <p class="muted" id="snapMeta"></p>
    </div>

    <div class="panel">
      <h3>已有快照</h3>
      <div class="scroll-box" style="max-height:500px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>快照</th><th>名称</th><th>备注</th><th>集</th>
              <th>文件</th><th>图片</th><th>时间</th><th>操作</th></tr>
        </thead><tbody id="snapBody"></tbody></table>
      </div>
    </div>
  </section>
</template>
