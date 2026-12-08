<script setup>
// 成本（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-usage">
    <div class="panel">
      <h2>用量统计</h2>
      <p class="muted" style="margin-bottom:16px;">
        每次调用模型产生的消耗都会记进数据库（projects/.usage.db）。
      </p>

      <div id="usageCards" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-bottom:20px;"></div>

      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:16px;">
        <select id="usageProject" style="padding:6px 10px;border:1px solid #d8dee6;border-radius:8px;"><option value="">全部项目</option></select>
        <select id="usageStage" style="padding:6px 10px;border:1px solid #d8dee6;border-radius:8px;">
          <option value="">全部阶段</option>
          <option value="script">剧本</option>
          <option value="image">出图</option>
          <option value="video">视频</option>
          <option value="tts">配音</option>
          <option value="bgm">配乐</option>
          <option value="edit">剪辑</option>
          <option value="scene3d">3D</option>
          <option value="radio">电台</option>
        </select>
        <button class="btn ghost" id="btnUsageRefresh">刷新</button>
        <span class="muted" id="usageInfo" style="font-size:12px;"></span>
      </div>
    </div>

    <div class="panel">
      <h2>按阶段</h2>
      <div id="usageByStage"></div>
    </div>

    <div class="panel">
      <h2>按服务商</h2>
      <div id="usageByProvider"></div>
    </div>

    <div class="panel">
      <h2>最近调用</h2>
      <div id="usageRows"></div>
    </div>
  </section>
</template>
