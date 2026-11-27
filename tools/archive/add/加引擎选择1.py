# -*- coding: utf-8 -*-
"""给新建任务加模型选择。

1. 前端：新建剧集表单里加「引擎」折叠区，7 个下拉
2. 后端：/api/jobs 接受 providers 参数，传给 Orchestrator
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)
changes = []

# ============ 1. 在「开始生成」按钮前插入引擎选择区 ============
OLD = '''      <div style="margin-top:16px; display:flex; gap:12px; align-items:center;">
        <button class="primary" id="btnStart">开始生成</button>
        <span class="muted" id="startHint"></span>
      </div>'''

NEW = '''      <!-- 引擎选择（可选，留空用默认） -->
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
      </div>'''

if OLD in c:
    c = c.replace(OLD, NEW, 1)
    changes.append("加引擎选择 UI")

# ============ 2. JS：加载选项 + 提交时带上 ============
OLD_JS = '''/* ---------------- 设置 ---------------- */
const PKEYS = [['setScript','SCRIPT_PROVIDER','script'],'''

NEW_JS = '''/* ---------------- 新建任务的引擎选择 ---------------- */
const JOB_ENGINE_KEYS = ['script', 'image', 'video', 'tts', 'bgm', 'edit'];
let JOB_ENGINE_CACHE = null;

async function initJobEngines() {
  // 折叠开关
  const toggle = $('#engineToggle');
  if (toggle && !toggle.dataset.bound) {
    toggle.dataset.bound = '1';
    toggle.onclick = () => {
      const box = $('#engineBox');
      const arrow = $('#engineArrow');
      const open = box.style.display !== 'none';
      box.style.display = open ? 'none' : '';
      arrow.textContent = open ? '▸' : '▾';
    };
  }

  // 重置按钮
  const reset = $('#btnEngineReset');
  if (reset && !reset.dataset.bound) {
    reset.dataset.bound = '1';
    reset.onclick = () => {
      document.querySelectorAll('[data-job-engine]').forEach(s => {
        s.value = '';
      });
      updateEngineSummary();
    };
  }

  // 只在第一次加载时拉取
  if (JOB_ENGINE_CACHE) return;

  try {
    const s = await api('/api/settings');
    JOB_ENGINE_CACHE = s;

    for (const kind of JOB_ENGINE_KEYS) {
      const sel = document.querySelector(`[data-job-engine="${kind}"]`);
      if (!sel) continue;
      const opts = (s.providers && s.providers[kind]) || [];
      const def = s.values[`${kind.toUpperCase()}_PROVIDER`] || '';

      sel.innerHTML = `<option value="">（默认：${def || '未设置'}）</option>` +
        opts.map(o => `<option value="${o}">${o}${o === def ? ' ★' : ''}</option>`).join('');
      sel.onchange = updateEngineSummary;
    }
    updateEngineSummary();
  } catch (e) {
    console.warn('加载引擎选项失败', e);
  }
}

function updateEngineSummary() {
  const picked = [];
  document.querySelectorAll('[data-job-engine]').forEach(sel => {
    if (sel.value) picked.push(sel.value);
  });
  const el = $('#engineSummary');
  if (!el) return;
  if (!picked.length) {
    el.textContent = '（用设置页的默认值）';
    el.style.color = '';
  } else {
    el.textContent = '（本次指定：' + picked.join(' / ') + '）';
    el.style.color = '#1c7ed6';
  }
}

/* ---------------- 设置 ---------------- */
const PKEYS = [['setScript','SCRIPT_PROVIDER','script'],'''

if OLD_JS in c:
    c = c.replace(OLD_JS, NEW_JS, 1)
    changes.append("加引擎 JS 逻辑")

# ============ 3. 提交时收集 providers ============
OLD_SUBMIT = '''  $('#btnStart').disabled = true;'''

# 找到 btnStart 的具体代码
idx = c.find("$('#btnStart').onclick")
if idx >= 0:
    seg = c[idx:idx + 1800]
    print("=== btnStart.onclick 现有代码 ===")
    print(seg[:1500])
    print()

io.open(HTML, 'w', encoding='utf-8').write(c)
print("长度: %d -> %d" % (orig, len(c)))
print("修改:", changes)
