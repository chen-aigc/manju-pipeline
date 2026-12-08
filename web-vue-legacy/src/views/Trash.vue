<script setup>
// 回收站（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-trash">
    <div class="panel">
      <h2>回收站</h2>
      <div class="row">
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnTrashReload">刷新</button>
          <button class="ghost" id="btnTrashPurgeExpired">清理过期</button>
        </div>
        <div style="margin-left:auto;display:flex;align-items:flex-end;gap:8px;">
          <button id="btnTrashClear" style="background:#e5484d;color:#fff">清空回收站</button>
        </div>
      </div>
      <p class="muted" id="trashMeta">加载中...</p>
    </div>

    <div class="panel">
      <h3>回收站条目</h3>
      <div class="scroll-box" style="max-height:600px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>时间</th><th>操作</th><th>发起人</th><th>条目数</th>
              <th>大小</th><th>剩余天数</th><th>状态</th><th>操作</th></tr>
        </thead><tbody id="trashBody"></tbody></table>
      </div>
    </div>

    <!-- 单条详情 -->
    <div id="trashDetail" class="panel" style="display:none">
      <h3 id="trashDetailTitle">条目详情</h3>
      <div class="scroll-box" style="max-height:400px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>文件名</th><th>类型</th><th>大小</th><th>原路径</th></tr>
        </thead><tbody id="trashDetailBody"></tbody></table>
      </div>
    </div>
  </section>
</template>
