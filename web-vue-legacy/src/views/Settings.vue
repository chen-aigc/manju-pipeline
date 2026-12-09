<script setup>
// 设置（从 legacy 单文件迁移，HTML 原样保留以保证视觉一致）
// TODO: 把写死的 DOM 换成响应式数据 + 接接口（接口清单见 backend routers）
</script>

<template>
<section id="view-settings">
    <div class="panel">
      <h2>引擎选择</h2>
      <p class="muted" style="margin-bottom:16px;">
        每一行是这个环节用什么工具。不确定就保持默认，不会出错。
      </p>

      <div class="set-row">
        <div class="set-label">
          <b>写剧本</b>
          <span>把剧情变成分镜表</span>
        </div>
        <div class="set-ctl">
          <select id="setScript"></select>
          <div class="set-hint" data-hint="script"></div>
        </div>
      </div>

      <div class="set-row">
        <div class="set-label">
          <b>画图</b>
          <span>生成每个镜头的画面</span>
        </div>
        <div class="set-ctl">
          <select id="setImage"></select>
          <div class="set-hint" data-hint="image"></div>
        </div>
      </div>

      <div class="set-row">
        <div class="set-label">
          <b>做视频</b>
          <span>让画面动起来（可选）</span>
        </div>
        <div class="set-ctl">
          <select id="setVideo"></select>
          <div class="set-hint" data-hint="video"></div>
        </div>
      </div>

      <div class="set-row">
        <div class="set-label">
          <b>配音</b>
          <span>把台词念出来</span>
        </div>
        <div class="set-ctl">
          <select id="setTts"></select>
          <div class="set-hint" data-hint="tts"></div>
        </div>
      </div>

      <div class="set-row">
        <div class="set-label">
          <b>背景音乐</b>
          <span>成片的氛围音</span>
        </div>
        <div class="set-ctl">
          <select id="setBgm"></select>
          <div class="set-hint" data-hint="bgm"></div>
        </div>
      </div>

      <div class="set-row">
        <div class="set-label">
          <b>剪辑</b>
          <span>把镜头拼成成片</span>
        </div>
        <div class="set-ctl">
          <select id="setEdit"></select>
          <div class="set-hint" data-hint="edit"></div>
        </div>
      </div>

      <div class="set-row">
        <div class="set-label">
          <b>报表</b>
          <span>记录每集花了多少钱</span>
        </div>
        <div class="set-ctl">
          <select id="setLog"></select>
          <div class="set-hint" data-hint="log"></div>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>画风</h2>
      <p class="muted" style="margin-bottom:16px;">
        所有出图都会自动加上这段描述。换风格只需要改这里，随时可切。
      </p>

      <div class="set-row">
        <div class="set-label">
          <b>风格预设</b>
          <span>点一下立刻生效</span>
        </div>
        <div class="set-ctl">
          <div id="stylePresets" style="display:flex;flex-wrap:wrap;gap:8px;"></div>
          <div class="set-hint" id="styleCurrent"></div>
        </div>
      </div>

      <div class="set-row">
        <div class="set-label">
          <b>自定义描述</b>
          <span>留空 = 不加任何画风</span>
        </div>
        <div class="set-ctl">
          <textarea id="styleSuffix" rows="3" spellcheck="false"
            placeholder="例：中国水墨画风格，宣纸质感，水墨笔触明显"
            style="width:100%;resize:vertical;padding:10px;border:1px solid #d8dee6;border-radius:8px;font-size:13px;line-height:1.6;"></textarea>
          <div style="margin-top:8px;display:flex;gap:8px;">
            <button class="btn" id="btnStyleSave">保存画风</button>
            <button class="btn ghost" id="btnStyleClear">清空（不加水墨）</button>
          </div>
          <div class="set-hint" id="styleMsg"></div>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>成片输出</h2>
      <div class="set-row">
        <div class="set-label">
          <b>抽卡尺寸</b>
          <span>出图时用多大画</span>
        </div>
        <div class="set-ctl">
          <select id="setGenSize">
            <option value="draft">720×1280（快，约 13 秒/张）</option>
            <option value="final">1080×1920（慢，约 23 秒/张）</option>
          </select>
          <div class="set-hint" id="genSizeHint"></div>
        </div>
      </div>
      <div class="set-row">
        <div class="set-label">
          <b>输出分辨率</b>
          <span>成片最后输出的尺寸</span>
        </div>
        <div class="set-ctl">
          <select id="setOutputRes">
            <option value="720p">720×1280（省空间）</option>
            <option value="1080p">1080×1920（推荐）</option>
            <option value="4k">2160×3840（4K 展示用）</option>
          </select>
          <div class="set-hint" id="resHint"></div>
        </div>
      </div>
    </div>

    <div class="panel">
      <h2>花费限制</h2>
      <div class="row">
        <div>
          <label>单集视频预算（元）</label>
          <input id="setVideoBudget" type="number" step="1">
          <div class="set-hint">超了会停下问你。填 0 表示不限。</div>
        </div>
        <div>
          <label>总额告警线（元）</label>
          <input id="setCostAlert" type="number" step="1">
          <div class="set-hint">超过只提示，不中断。</div>
        </div>
      </div>
      <button class="primary" id="btnSaveSettings">保存设置</button>
      <span class="muted" id="setHint" style="margin-left:10px;"></span>
    </div>

    <div class="panel">
      <div style="display:flex; align-items:center; margin-bottom:10px;">
        <h2 style="margin:0;">环境状态</h2>
        <button class="ghost" id="btnHealthFix" style="margin-left:auto;">🔧 一键体检并修复</button>
      </div>
      <div id="envStatus" class="muted">读取中…</div>
      <div id="healthLog" class="hide"
           style="margin-top:12px; max-height:300px; overflow:auto;
                  background:var(--panel2); border-radius:8px; padding:12px;
                  font-family:Consolas,monospace; font-size:12px;
                  white-space:pre-wrap; line-height:1.6;"></div>
    </div>

    <div class="panel">
      <h2>磁盘清理</h2>
      <p class="muted" style="margin-bottom:12px;">
        每个 history 目录只保留最近几份旧版本，其余删掉；回收站超过 7 天的自动清空。
      </p>
      <div class="row">
        <div style="flex:0 0 140px">
          <label>保留份数</label>
          <input id="cleanKeep" type="number" value="3" min="1" max="20">
        </div>
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button class="ghost" id="btnCleanPreview">先看能省多少</button>
          <button class="ghost" id="btnCleanRun">执行清理</button>
        </div>
      </div>
      <p class="muted" id="cleanResult" style="margin-top:10px;"></p>
    </div>
  </section>
</template>
