<script setup>
// 成片（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-chapter">
    <div class="panel">
      <div style="display:flex; align-items:center; gap:12px; flex-wrap:wrap;">
        <h2 style="margin:0;" id="chTitle">成片</h2>
        <span class="chip" id="chBadge">—</span>
        <div style="margin-left:auto; display:flex; gap:8px; flex-wrap:wrap;">
          <a id="chDownload" class="ghost" download
             style="text-decoration:none; padding:7px 14px;">⬇ 下载视频</a>
          <a id="chReport" class="ghost" download
             style="text-decoration:none; padding:7px 14px;">📊 报表</a>
          <a id="chPack" class="ghost" download
             style="text-decoration:none; padding:7px 14px;">📦 素材包</a>
          <button class="ghost" id="btnRetry">🔄 重做出错项</button>
        </div>
      </div>
      <p class="muted" id="chMeta" style="margin-top:8px;"></p>
    </div>

    <div class="flex2">
      <!-- 左：播放器 + 统计 + 成本 -->
      <div class="col video-col-side">
        <div class="panel" style="padding:14px;">
          <div class="video-box">
            <video id="chVideo" controls playsinline></video>
          </div>
          <div class="stat-row" id="chStats"></div>
        </div>

        <div class="panel">
          <h2>成本明细</h2>
          <div id="chCost"></div>
        </div>

        <div class="panel" id="chTodoPanel">
          <h2>待处理</h2>
          <div id="chTodos"><p class="muted">没有待处理项</p></div>
        </div>
      </div>

      <!-- 右：分镜 + 时间轴 + 字幕 -->
      <div class="col">
        <div class="panel">
          <div style="display:flex; align-items:center; gap:10px; margin-bottom:12px;">
            <h2 style="margin:0;">分镜</h2>
            <span class="muted" id="chShotCount"></span>
            <div style="margin-left:auto; display:flex; gap:6px;">
              <button class="ghost on" id="btnGrid">网格</button>
              <button class="ghost" id="btnList">列表</button>
            </div>
          </div>

          <div id="chTimeline" class="timeline"></div>

          <div class="grid" id="chShots"></div>
          <div class="hide" id="chShotList"></div>
        </div>

        <div class="panel">
          <h2>字幕 <span class="muted" id="chSrtCount"></span></h2>
          <div id="chSrt" style="max-height:240px; overflow:auto; font-size:13px;"></div>
        </div>
      </div>
    </div>
  </section>
</template>
