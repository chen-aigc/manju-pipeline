<script setup>
// 记忆（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-memory">
    <div class="panel">
      <h2>记忆库</h2>
      <div class="row">
        <div style="flex:0 0 260px">
          <label>项目</label>
          <select id="memProject"></select>
        </div>
        <div style="display:flex; align-items:flex-end; gap:10px;">
          <button class="ghost" id="btnMemReload">刷新</button>
          <button class="primary" id="btnMemSave">保存修改</button>
          <span class="muted" id="memHint"></span>
        </div>
      </div>
      <p class="muted" id="memMeta"></p>
    </div>

    <div class="panel">
      <div style="display:flex; align-items:center; margin-bottom:10px;">
        <h2 style="margin:0;">角色 <span class="muted" style="font-size:12px;">（外貌决定出图一致性）</span></h2>
        <button class="ghost" id="btnAddChar" style="margin-left:auto;">＋ 新增角色</button>
      </div>
      <div id="charForm" class="mini-form hide">
        <div class="row" style="margin-bottom:8px;">
          <div style="flex:0 0 120px">
            <label>名字</label><input id="ncName" placeholder="林越">
          </div>
          <div style="flex:0 0 150px">
            <label>声音</label>
            <select id="ncVoice">
              <option value="zh-CN-YunxiNeural">男声·云希</option>
              <option value="zh-CN-YunjianNeural">男声·云健</option>
              <option value="zh-CN-XiaoxiaoNeural">女声·晓晓</option>
              <option value="zh-CN-XiaoyiNeural">女声·晓伊</option>
            </select>
          </div>
          <div style="flex:0 0 100px">
            <label>Seed</label><input id="ncSeed" type="number" placeholder="可选">
          </div>
        </div>
        <label>中文外貌</label>
        <input id="ncCn" placeholder="黑发少年，青绿汉服，腰间挂断剑">
        <label style="margin-top:8px;">英文外貌（给画图用，可留空自动翻译不了就手填）</label>
        <input id="ncEn" placeholder="1boy, black hair, green hanfu, broken sword">
        <div style="margin-top:10px; display:flex; gap:8px;">
          <button class="primary" id="btnSaveChar">保存</button>
          <button class="ghost" id="btnCancelChar">取消</button>
        </div>
      </div>
      <div id="memChars"></div>
    </div>

    <div class="panel">
      <div style="display:flex; align-items:center; margin-bottom:10px;">
        <h2 style="margin:0;">道具 <span class="muted" style="font-size:12px;">（防止剑变镰刀）</span></h2>
        <button class="ghost" id="btnAddProp" style="margin-left:auto;">＋ 新增道具</button>
      </div>
      <div id="propForm" class="mini-form hide">
        <div class="row" style="margin-bottom:8px;">
          <div style="flex:0 0 140px">
            <label>名字</label><input id="npName" placeholder="断剑">
          </div>
          <div>
            <label>外观（英文）</label>
            <input id="npApp" placeholder="broken sword, rusty blade, wooden hilt">
          </div>
        </div>
        <div class="row" style="margin-bottom:8px;">
          <div><label>持有者</label><input id="npHolder" placeholder="林越"></div>
          <div><label>位置</label><input id="npLoc" placeholder="腰间"></div>
        </div>
        <div style="margin-top:10px; display:flex; gap:8px;">
          <button class="primary" id="btnSaveProp">保存</button>
          <button class="ghost" id="btnCancelProp">取消</button>
        </div>
      </div>
      <div id="memProps"></div>
    </div>

    <div class="panel">
      <h2>世界观</h2>
      <div class="row">
        <div>
          <label>地点（每行一个：名称 = 描述）</label>
          <textarea id="memLocations" rows="4"></textarea>
        </div>
        <div>
          <label>规则（每行一条）</label>
          <textarea id="memRules" rows="4"></textarea>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>剧情与伏笔</h2>
      <div class="row">
        <div style="flex:0 0 120px">
          <label>当前章</label>
          <input id="memChapter" type="number">
        </div>
        <div>
          <label>进度</label>
          <input id="memProgress">
        </div>
      </div>
      <label>未回收伏笔（每行一条）</label>
      <textarea id="memFore" rows="3"></textarea>
    </div>
  </section>
</template>
