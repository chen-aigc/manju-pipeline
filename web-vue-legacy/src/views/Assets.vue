<script setup>
// 素材（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-assets">
    <div class="panel">
      <h2>素材资产</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="astProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="astChapter"></select>
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnAstReload">刷新</button>
          <button class="ghost" id="btnOrganize" title="把 manual/_inbox 里的文件自动分类归档">整理人工素材</button>
          <button id="btnExportPack" title="整理成标准化素材包，可交给剪辑团队">导出素材包</button>
          <label style="display:flex;align-items:center;gap:6px;font-size:13px">
            <input type="checkbox" id="astOnlyProblem"> 只看缺失
          </label>
        </div>
      </div>
      <p class="muted" id="astMeta"></p>

      <div id="organizeResult" class="hide"
        style="margin-top:16px;padding:14px;background:#fff8e6;
        border:1px solid #f0dca8;border-radius:10px;font-size:13px;">
        <b>人工素材整理</b>
        <div id="organizeDetail" style="margin-top:8px;line-height:1.8;"></div>
      </div>

      <div id="pendingPanel" class="hide"
        style="margin-top:16px;padding:14px;background:#fdf2f2;
        border:1px solid #f5c2c2;border-radius:10px;">
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;">
          <b>待确认素材 <span id="pendingCount" class="muted"></span></b>
          <div style="display:flex;gap:8px;">
            <button class="ghost" id="btnPendingReload" style="font-size:12px;">刷新</button>
            <button class="ghost" id="btnPendingClear" style="font-size:12px;">全部清理</button>
          </div>
        </div>
        <div id="pendingList"></div>
      </div>

      <div id="packResult" class="hide"
        style="margin-top:16px;padding:14px;background:#f0f7ff;
        border:1px solid #cfe3ff;border-radius:10px;font-size:13px;">
        <b>素材包已生成</b>
        <div id="packDetail" style="margin-top:8px;line-height:1.8;"></div>
        <div style="margin-top:10px;">
          <a id="packDownload" class="btn" style="display:none;
            text-decoration:none;padding:6px 16px;border-radius:8px;
            background:#1a7f37;color:#fff;font-size:13px;">下载 zip</a>
        </div>
      </div>
    </div>

    <!-- 批量操作栏 -->
    <div class="panel" id="batchBar" style="display:none">
      <div class="row">
        <div style="flex:1">
          <b>已选 <span id="batchCount">0</span> 个镜头</b>
          <span class="muted" style="font-size:12px" id="batchList"></span>
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px;">
          <select id="batchOp" style="width:180px">
            <option value="redo">重做（清状态）</option>
            <option value="choose">统一选用版本</option>
            <option value="priority">标记高优先级</option>
            <option value="delete">删除产物</option>
          </select>
          <input id="batchVersion" placeholder="版本如 v001" style="width:110px">
          <button class="ghost" id="btnBatchPreview">预览</button>
          <button id="btnBatchExec" style="background:#e5484d;color:#fff">执行</button>
          <button class="ghost" id="btnBatchClear">清空选择</button>
        </div>
      </div>
    </div>

    <!-- 素材列表 -->
    <div class="panel">
      <div class="scroll-box" style="max-height:600px;overflow:auto">
        <table class="tbl"><thead>
          <tr>
            <th style="width:34px"><input type="checkbox" id="astSelectAll"></th>
            <th>镜</th><th>类型</th><th>人物</th><th>场景</th>
            <th>静帧</th><th>视频</th><th>音频</th><th>变体</th>
            <th>状态</th><th>操作</th>
          </tr>
        </thead><tbody id="astBody"></tbody></table>
      </div>
    </div>

    <!-- 单镜详情抽屉 -->
    <div id="shotDetail" class="panel" style="display:none">
      <h3 id="shotDetailTitle">镜头详情</h3>
      <div class="row">
        <div style="flex:0 0 300px">
          <div id="shotPreview" style="background:#f5f5f5;border-radius:6px;padding:8px;text-align:center;min-height:200px">
            <span class="muted">无预览</span>
          </div>
        </div>
        <div style="flex:1">
          <div id="shotInfo" style="font-size:13px"></div>
        </div>
      </div>

      <h4>变体列表</h4>
      <div class="scroll-box" style="max-height:240px;overflow:auto">
        <table class="tbl"><thead>
          <tr><th>版本</th><th>种子</th><th>大小</th><th>时间</th><th>状态</th><th>操作</th></tr>
        </thead><tbody id="shotVariants"></tbody></table>
      </div>

      <h4>更换素材</h4>
      <div class="row">
        <div style="flex:0 0 140px">
          <label>类型</label>
          <select id="replaceKind">
            <option value="image">静帧图片</option>
            <option value="video">视频</option>
          </select>
        </div>
        <div style="flex:1">
          <label>选择文件</label>
          <input type="file" id="replaceFile" accept="image/*,video/*">
        </div>
        <div style="display:flex;align-items:flex-end;">
          <button class="ghost" id="btnReplace">上传替换</button>
        </div>
      </div>
      <p class="muted" style="font-size:11px">替换前会自动备份旧版到版本库。</p>
    </div>
  </section>
</template>
