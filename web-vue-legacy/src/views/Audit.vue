<script setup>
// 审核（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-audit">
    <div class="panel">
      <h2>质量审核（一致性检查）</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="auditProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="auditChapter"></select>
        </div>
        <div style="flex:0 0 160px">
          <label>模式</label>
          <select id="auditMode">
            <option value="relative">相对（找离群的）</option>
            <option value="absolute">绝对（按阈值）</option>
          </select>
        </div>
        <div style="flex:0 0 140px">
          <label>离群比例 / 阈值</label>
          <input id="auditCutoff" type="number" step="0.05" min="0" value="0">
        </div>
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button id="btnAuditRun">开始审核</button>
          <button class="ghost" id="btnAuditLoad">读上次结果</button>
        </div>
      </div>
      <p class="muted" id="auditMeta"></p>
      <div class="scroll-box" style="max-height:520px; overflow:auto; margin-top:10px;">
        <table class="tbl"><thead>
          <tr><th>镜头</th><th>结论</th><th>中位相似度</th>
              <th>最差</th><th>说明</th></tr>
        </thead><tbody id="auditBody"></tbody></table>
      </div>
    </div>

    <!-- ========== 批内聚类离群检测 ========== -->
    <div class="panel" style="margin-top:14px">
      <h2>批内聚类离群检测</h2>
      <p class="muted">
        和上面那个不一样：上面是拿每张图跟基准比，这里是把同一角色的所有镜头
        放一起互相比，找出「和同批角色都不像」的那几镜。
        判据用中位数 + MAD（不是标准差）——一组正常镜头的标准差太小，
        用它会误报；而真有离群时标准差又会被离群点自己拉大，反而抓不到。
      </p>
      <div class="row">
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button class="ghost" id="btnClusterLoad">读上次结果</button>
          <button class="ghost" id="btnClusterRun">现在跑一次</button>
        </div>
      </div>
      <p class="muted" id="clusterMeta"></p>
      <div class="scroll-box" style="max-height:420px; overflow:auto; margin-top:10px;">
        <table class="tbl"><thead>
          <tr><th>角色</th><th>镜数</th><th>中位数</th><th>MAD</th>
              <th>疑似离群</th><th>整组质量</th></tr>
        </thead><tbody id="clusterBody"></tbody></table>
      </div>
    </div>

    <!-- ========== 角色三视图状态 ========== -->
    <div class="panel" style="margin-top:14px">
      <h2>角色三视图状态</h2>
      <p class="muted">
        有正面/侧面/背面时，出图会把三张拼成一张横排图当参考——
        信息量翻三倍，但仍然只占一个参考图名额。
        实测角色一致度：单张约 70%，严格三视图约 85%。
        前提是三张图必须同服装、同姿势、同背景，仅角度不同。
      </p>
      <p class="muted" id="charMeta"></p>
      <div class="scroll-box" style="max-height:420px; overflow:auto; margin-top:10px;">
        <table class="tbl"><thead>
          <tr><th>角色</th><th>目录</th><th>三视图</th><th>拼图</th></tr>
        </thead><tbody id="charBody"></tbody></table>
      </div>
    </div>
  </section>
</template>
