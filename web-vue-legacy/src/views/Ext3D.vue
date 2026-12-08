<script setup>
// 3D（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-ext3d">
    <div class="panel">
      <h2>3D 场景渲染</h2>
      <div class="row">
        <div style="flex:0 0 220px">
          <label>渲染器</label>
          <select id="d3Renderer"></select>
        </div>
        <div style="flex:0 0 260px">
          <label>场景</label>
          <select id="d3Scene"></select>
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px">
          <button class="ghost" id="btnD3Reload">刷新</button>
        </div>
      </div>
      <p class="muted" id="d3Meta">加载中...</p>
    </div>

    <div class="panel">
      <h3>渲染参数</h3>
      <div class="row">
        <div style="flex:0 0 110px">
          <label>宽</label>
          <input id="d3W" type="number" value="1080" min="64" max="3840">
        </div>
        <div style="flex:0 0 110px">
          <label>高</label>
          <input id="d3H" type="number" value="1920" min="64" max="3840">
        </div>
        <div style="flex:0 0 90px">
          <label>FPS</label>
          <input id="d3Fps" type="number" value="24" min="1" max="60">
        </div>
        <div style="flex:0 0 110px">
          <label>时长(秒)</label>
          <input id="d3Dur" type="number" value="3" min="0.2" max="60" step="0.5">
        </div>
        <div style="flex:0 0 110px">
          <label>采样</label>
          <input id="d3Samples" type="number" value="16" min="1" max="512">
        </div>
        <div style="flex:0 0 170px">
          <label>引擎</label>
          <select id="d3Engine">
            <option value="BLENDER_EEVEE">EEVEE（快）</option>
            <option value="CYCLES">Cycles（真实）</option>
            <option value="BLENDER_WORKBENCH">Workbench（纯色）</option>
          </select>
        </div>
        <div style="flex:0 0 130px">
          <label>透明背景</label>
          <select id="d3Alpha">
            <option value="1">是（RGBA）</option>
            <option value="0">否</option>
          </select>
        </div>
      </div>

      <h4 style="margin-top:14px">相机轨迹</h4>
      <div class="muted" style="font-size:11px;margin-bottom:8px">
        留空则用静止相机。每行一个关键帧：帧号, x, y, z, 俯仰, 偏航, 焦距
      </div>
      <textarea id="d3Keys" rows="4" style="font-family:monospace;font-size:12px"
        placeholder="0, 5, -5, 3, 60, 45, 50
30, 4, -6, 3, 60, 30, 50"></textarea>

      <div style="margin-top:14px;display:flex;gap:10px;align-items:center">
        <button class="primary" id="btnD3Render">开始渲染</button>
        <button class="ghost" id="btnD3Preview">预检</button>
        <span class="muted" id="d3Hint"></span>
      </div>
    </div>

    <div class="panel" id="d3ResultPanel" style="display:none">
      <h3>渲染结果</h3>
      <div id="d3Result"></div>
      <div id="d3Frames" style="display:flex;gap:6px;flex-wrap:wrap;margin-top:12px"></div>
    </div>
  </section>
</template>
