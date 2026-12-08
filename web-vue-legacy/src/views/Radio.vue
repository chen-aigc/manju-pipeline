<script setup>
// 电台（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-radio">
    <div class="panel">
      <h2>电台节目</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>渲染器</label>
          <select id="rdProvider"></select>
        </div>
        <div style="flex:1">
          <label>节目标题</label>
          <input id="rdTitle" placeholder="例如：深夜茶馆 第 1 期">
        </div>
        <div style="flex:0 0 180px">
          <label>主播音色</label>
          <select id="rdVoice">
            <option value="zh-CN-XiaoxiaoNeural">晓晓（女声）</option>
            <option value="zh-CN-YunxiNeural">云希（男声）</option>
            <option value="zh-CN-YunyangNeural">云扬（男声·新闻）</option>
            <option value="zh-CN-XiaoyiNeural">晓伊（女声·活泼）</option>
            <option value="zh-CN-YunjianNeural">云健（男声·解说）</option>
          </select>
        </div>
      </div>
      <label style="margin-top:8px">BGM 文件路径（可选）</label>
      <input id="rdBgm" placeholder="D:\...\music.mp3">
      <div class="row" style="margin-top:8px">
        <div style="flex:0 0 160px">
          <label>BGM 音量</label>
          <input id="rdBgmVol" type="number" value="0.25" min="0" max="1" step="0.05">
        </div>
      </div>
    </div>

    <div class="panel">
      <div style="display:flex;align-items:center;justify-content:space-between">
        <h3 style="margin:0">节目段落</h3>
        <div style="display:flex;gap:8px">
          <button class="ghost" id="btnRdAddSpeech">+ 口播</button>
          <button class="ghost" id="btnRdAddSilence">+ 静音</button>
        </div>
      </div>
      <div id="rdSegments" style="margin-top:12px"></div>
      <p class="muted" id="rdEstimate" style="margin-top:10px"></p>
    </div>

    <div class="panel">
      <div style="display:flex;gap:10px;align-items:center">
        <button class="primary" id="btnRdRender">生成电台</button>
        <button class="ghost" id="btnRdPreview">预检</button>
        <span class="muted" id="rdHint"></span>
      </div>
    </div>

    <div class="panel" id="rdResultPanel" style="display:none">
      <h3>输出</h3>
      <div id="rdResult"></div>
      <div id="rdSubtitle" style="margin-top:12px;font-size:12px;
           background:#f8f9fa;padding:12px;border-radius:6px;
           white-space:pre-wrap;max-height:300px;overflow:auto"></div>
    </div>
  </section>
</template>
