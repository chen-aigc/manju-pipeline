<script setup>
// 总览（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-home">
    <div class="hero">
      <div class="hero-text">
        <h2>一句话，出一集漫剧</h2>
        <p>填个剧名和剧情，剩下的交给系统：剧本 → 分镜 → 画面 → 配音 → 成片</p>
      </div>
      <div class="stat-row" style="flex:0 0 420px;" id="homeStats"></div>
    </div>

    <div class="panel" id="envWarn" style="display:none;">
      <div id="envWarnText" class="muted"></div>
    </div>

    <div class="panel">
      <h2>新建剧集</h2>
      <div class="row">
        <div style="flex:1.2">
          <label>剧名</label>
          <input id="newName" placeholder="例如：修仙赘婿">
        </div>
        <div style="flex:0 0 96px">
          <label>起始集</label>
          <input id="newChapter" type="number" value="1" min="1">
        </div>
        <div style="flex:0 0 110px">
          <label>连续生成</label>
          <input id="newCount" type="number" value="1" min="1" max="30">
        </div>
        <div style="flex:0 0 190px">
          <label>镜头数</label>
          <div class="shot-box">
            <input id="newShots" type="number" min="4" max="200" step="1"
                   value="40" class="shot-num">
            <input id="newShotsRange" type="range" min="10" max="120" step="5"
                   value="40" class="shot-range">
          </div>
        </div>
      </div>

      <label>剧情（一句话或一段，越具体越好）</label>
      <textarea id="newTopic" rows="3"
        placeholder="废柴赘婿觉醒签到系统，第一章发现断剑，被老者找上门……"></textarea>

      <div style="margin-top:10px; display:flex; gap:8px; flex-wrap:wrap; align-items:center;">
        <span class="muted" style="font-size:12px;">试试模板：</span>
        <button class="ghost tpl" data-tpl="废柴赘婿林越被妻子当众退婚，羞辱中觉醒签到系统，第一天签到得到一把锈蚀断剑，夜里一位神秘老者找上门来。">修仙逆袭</button>
        <button class="ghost tpl" data-tpl="都市小职员意外获得读心术，在董事会上看穿所有人的算计，一步步反杀。">都市异能</button>
        <button class="ghost tpl" data-tpl="雨夜，刑警在废弃厂房发现一具尸体，现场只留下一枚旧怀表，钟表停在多年前的一场大火。">悬疑推理</button>
        <button class="ghost tpl" data-tpl="十年前灭门惨案，唯一幸存的少年隐姓埋名归来，以琴师身份进入仇人府邸。">古风复仇</button>
      </div>

      <!-- 引擎选择（可选，留空用默认） -->
      <div style="margin-top:14px">
        <div style="display:flex;align-items:center;gap:8px;cursor:pointer"
             id="engineToggle">
          <span style="font-size:13px;font-weight:600">引擎选择</span>
          <span class="muted" style="font-size:11px" id="engineSummary">
            （用设置页的默认值）
          </span>
          <span class="muted" style="font-size:11px;margin-left:auto" id="engineArrow">▸</span>
        </div>
        <div id="engineBox" style="display:none;margin-top:10px;
             background:#f8f9fa;border-radius:6px;padding:12px">
          <div class="muted" style="font-size:11px;margin-bottom:10px">
            不选就沿用「设置」页的默认引擎。这里只对本次任务生效。
          </div>
          <div style="display:grid;grid-template-columns:repeat(2,1fr);gap:10px">
            <div>
              <label style="font-size:11px">写剧本</label>
              <select id="jobScript" data-job-engine="script"></select>
            </div>
            <div>
              <label style="font-size:11px">画图</label>
              <select id="jobImage" data-job-engine="image"></select>
            </div>
            <div>
              <label style="font-size:11px">做视频</label>
              <select id="jobVideo" data-job-engine="video"></select>
            </div>
            <div>
              <label style="font-size:11px">配音</label>
              <select id="jobTts" data-job-engine="tts"></select>
            </div>
            <div>
              <label style="font-size:11px">背景音乐</label>
              <select id="jobBgm" data-job-engine="bgm"></select>
            </div>
            <div>
              <label style="font-size:11px">剪辑</label>
              <select id="jobEdit" data-job-engine="edit"></select>
            </div>
          </div>
          <div style="margin-top:10px;display:flex;gap:8px">
            <button class="ghost" id="btnEngineReset"
                    style="font-size:12px">全部用默认</button>
          </div>
        </div>
      </div>

      <div style="margin-top:16px; display:flex; gap:12px; align-items:center;">
        <button class="primary" id="btnStart">开始生成</button>
        <span class="muted" id="startHint"></span>
      </div>
    </div>

    <div class="panel">
      <div style="display:flex; align-items:center; margin-bottom:12px;">
        <h2 style="margin:0;">费用预估</h2>
        <span class="muted" style="margin-left:10px; font-size:12px;">
          跑之前先看要花多少，不用试错
        </span>
      </div>

      <div class="tier-row" id="tierRow">
        <button class="tier" data-tier="local">
          <b>全本地</b><span>约 1 元</span>
        </button>
        <button class="tier" data-tier="jimeng_mini">
          <b>即梦 Mini</b><span>最便宜，约 55 元</span>
        </button>
        <button class="tier" data-tier="720p">
          <b>可灵 720p</b><span>约 153 元</span>
        </button>
        <button class="tier on" data-tier="1080p">
          <b>可灵 1080p</b><span>约 203 元</span>
        </button>
        <button class="tier" data-tier="4k">
          <b>4K 原生</b><span>可灵，最贵</span>
        </button>
        <button class="tier" data-tier="4k_up">
          <b>4K 上采样</b><span>本地放大，免费</span>
        </button>
      </div>

      <div class="row" style="margin-top:12px;">
        <div style="flex:0 0 110px">
          <label>镜头数</label>
          <input id="estShots" type="number" value="40" min="1" max="500">
        </div>
        <div style="flex:0 0 110px">
          <label>每镜秒数</label>
          <input id="estSeconds" type="number" value="3" min="1" max="15" step="0.5">
        </div>
        <div style="flex:0 0 110px">
          <label>废片率 %</label>
          <input id="estWaste" type="number" value="25" min="0" max="100" step="5">
        </div>
        <div style="display:flex; align-items:flex-end;">
          <span class="muted" id="estTotalSec" style="font-size:12px;"></span>
        </div>
      </div>

      <div id="estResult" style="margin-top:14px;">
        <p class="muted">计算中…</p>
      </div>
    </div>

    <div class="panel">
      <div style="display:flex; align-items:center; margin-bottom:14px;">
        <h2 style="margin:0;">我的项目</h2>
        <button class="ghost" id="btnRefreshProj"
                style="margin-left:auto;">刷新</button>
      </div>
      <div id="projList"><p class="muted">还没有项目</p></div>
    </div>

    <div class="panel">
      <h2>最近任务</h2>
      <table class="tbl"><thead>
        <tr><th>项目</th><th>集</th><th>状态</th><th>耗时</th><th>时间</th></tr>
      </thead><tbody id="homeRecent"></tbody></table>
    </div>
  </section>
</template>
