<script setup>
// 剧情（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-story">
    <div class="panel">
      <h2>剧情状态（服装 / 伤痕跨镜传递）</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="storyProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="storyChapter"></select>
        </div>
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button class="ghost" id="btnStoryReload">刷新</button>
          <button class="ghost" id="btnStoryReset">清除状态</button>
        </div>
      </div>
      <p class="muted" id="storyMeta"></p>
      <div class="scroll-box" style="max-height:520px; overflow:auto; margin-top:10px;">
        <table class="tbl"><thead>
          <tr><th>镜头</th><th>场景</th><th>角色</th><th>服装</th>
              <th>伤痕</th><th>污迹</th><th>发型</th><th>光线</th></tr>
        </thead><tbody id="storyBody"></tbody></table>
      </div>
    </div>

    <div class="panel">
      <h3>模拟下一镜会继承什么</h3>
      <div class="row">
        <div style="flex:1">
          <label>角色（逗号分隔）</label>
          <input id="storyInheritChars" placeholder="林越,月白">
        </div>
        <div style="display:flex; align-items:flex-end;">
          <button class="ghost" id="btnStoryInherit">模拟</button>
        </div>
      </div>
      <pre class="muted" id="storyInheritOut" style="white-space:pre-wrap;
           background:var(--bg2,#f5f5f5); padding:10px; border-radius:6px;"></pre>
    </div>
  </section>
</template>
