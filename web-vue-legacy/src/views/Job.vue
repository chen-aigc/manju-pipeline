<script setup>
// 任务进度（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-job">
    <div class="panel">
      <div style="display:flex; align-items:center; gap:12px; margin-bottom:6px;">
        <h2 style="margin:0;" id="jobTitle">任务进度</h2>
        <span class="chip" id="jobStatusChip">—</span>
        <span class="muted" id="jobId" style="margin-left:auto; font-size:11px;"></span>
      </div>
      <p class="muted" id="jobMeta">还没有任务</p>

      <div style="display:flex; align-items:baseline; gap:10px; margin:18px 0 8px;">
        <span style="font-size:26px; font-weight:600;" id="jobPct">0%</span>
        <span class="muted" id="jobEta"></span>
      </div>
      <div class="bar" style="height:10px;"><i id="jobBar"></i></div>
      <div class="stages" id="jobStages"></div>

      <div style="margin-top:16px; display:flex; gap:10px; flex-wrap:wrap;">
        <button class="ghost" id="btnCancel">取消任务</button>
        <button class="ghost" id="btnOpenResult">看成片</button>
        <button class="ghost" id="btnOpenLogs">看日志</button>
      </div>
    </div>

    <div class="panel">
      <div style="display:flex; align-items:center; margin-bottom:10px;">
        <h2 style="margin:0;">任务队列</h2>
        <span class="muted" id="queueMeta" style="margin-left:10px;"></span>
        <button class="ghost" id="btnQueueRefresh" style="margin-left:auto;">刷新</button>
      </div>
      <div id="queueBox"><p class="muted">队列为空</p></div>
    </div>

    <div class="flex2">
      <div class="col">
        <div class="panel">
          <h2>各阶段进度</h2>
          <table class="tbl"><thead>
            <tr><th>阶段</th><th>状态</th><th>完成</th><th>耗时</th></tr>
          </thead><tbody id="jobStageTable"></tbody></table>
        </div>
        <div class="panel" id="jobChaptersPanel" style="display:none;">
          <h2>各集结果</h2>
          <table class="tbl"><thead>
            <tr><th>集</th><th>状态</th><th>成本(元)</th><th>待办</th><th></th></tr>
          </thead><tbody id="jobChapters"></tbody></table>
        </div>
      </div>
      <div class="col">
        <div class="panel">
          <h2>成本</h2>
          <div id="jobCostBox"><p class="muted">暂无记录</p></div>
        </div>
        <div class="panel">
          <h2>实时日志</h2>
          <div id="jobLogBox" style="max-height:220px; overflow:auto;
               font-family:Consolas,monospace; font-size:12px; line-height:1.7;">
            <p class="muted">暂无日志</p>
          </div>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>最近任务 <span class="muted" style="font-size:12px;">（点行可切换）</span></h2>
      <table class="tbl"><thead>
        <tr><th>项目</th><th>集</th><th>状态</th><th>阶段</th>
            <th>耗时</th><th>创建时间</th></tr>
      </thead><tbody id="jobList"></tbody></table>
    </div>
  </section>
</template>
