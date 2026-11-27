# -*- coding: utf-8 -*-
"""给 Web 前端加两个新页面：剧情状态 + 质量审核。

修改点：
    1. nav 里加两个按钮
    2. 在 view-settings 后面加两个 section
    3. show() 函数里加两个分支
    4. 加两个加载函数
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'

c = io.open(HTML, encoding='utf-8').read()
orig = c

# ---------- 1. nav 加按钮 ----------
old_nav = '''      <button data-view="logs">日志</button>
      <button data-view="settings">设置</button>'''
new_nav = '''      <button data-view="logs">日志</button>
      <button data-view="story">剧情状态</button>
      <button data-view="audit">质量审核</button>
      <button data-view="settings">设置</button>'''
assert old_nav in c, "nav 未找到"
c = c.replace(old_nav, new_nav, 1)

# ---------- 2. 加两个 section（插在 </section> 结束 settings 之后）----------
settings_start = c.index('<section id="view-settings"')
settings_end = c.index('</section>', settings_start) + len('</section>')

new_sections = '''

  <!-- ============ 剧情状态 ============ -->
  <section id="view-story" class="hide">
    <div class="panel">
      <h2>剧情状态（服装 / 伤痕跨镜传递）</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>项目</label>
          <select id="storyProject"></select>
        </div>
        <div style="flex:0 0 120px">
          <label>集</label>
          <select id="storyChapter"></select>
        </div>
        <div style="display:flex; align-items:flex-end; gap:8px;">
          <button class="ghost" id="btnStoryReload">刷新</button>
          <button class="ghost" id="btnStoryReset">清除状态</button>
        </div>
      </div>
      <p class="muted" id="storyMeta"></p>
      <div class="scroll-box" style="max-height:520px; overflow:auto; margin-top:10px;">
        <table class="tbl"><thead>
          <tr><th>镜头</th><th>场景</th><th>角色</th><th>服装</th>
              <th>伤痕</th><th>污迹</th><th>发型</th><th>光线</th></tr>
        </thead><tbody id="storyBody"></tbody></table>
      </div>
    </div>

    <div class="panel">
      <h3>模拟下一镜会继承什么</h3>
      <div class="row">
        <div style="flex:1">
          <label>角色（逗号分隔）</label>
          <input id="storyInheritChars" placeholder="林越,月白">
        </div>
        <div style="display:flex; align-items:flex-end;">
          <button class="ghost" id="btnStoryInherit">模拟</button>
        </div>
      </div>
      <pre class="muted" id="storyInheritOut" style="white-space:pre-wrap;
           background:var(--bg2,#f5f5f5); padding:10px; border-radius:6px;"></pre>
    </div>
  </section>

  <!-- ============ 质量审核 ============ -->
  <section id="view-audit" class="hide">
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
  </section>
'''

c = c[:settings_end] + new_sections + c[settings_end:]

# ---------- 3. show() 加分支 ----------
old_show = """  ['home','job','chapter','memory','logs','settings'].forEach(k => {"""
new_show = """  ['home','job','chapter','memory','logs','story','audit','settings'].forEach(k => {"""
assert old_show in c, "show() 列表未找到"
c = c.replace(old_show, new_show, 1)

old_show2 = """  if (v === 'logs') initLogs();
  if (v === 'settings') loadSettings();"""
new_show2 = """  if (v === 'logs') initLogs();
  if (v === 'story') initStory();
  if (v === 'audit') initAudit();
  if (v === 'settings') loadSettings();"""
assert old_show2 in c, "show() 分支未找到"
c = c.replace(old_show2, new_show2, 1)

# ---------- 4. 加 JS 函数（插在 show() 之前）----------
js_fns = '''
/* ================= 剧情状态 ================= */
async function initStory() {
  const sel = $('#storyProject');
  if (!sel.options.length) {
    try {
      const r = await fetch('/api/projects');
      const d = await r.json();
      (d.projects || d || []).forEach(p => {
        const name = typeof p === 'string' ? p : p.name;
        sel.add(new Option(name, name));
      });
    } catch (e) { console.warn(e); }
  }
  fillChapterSelect('storyProject', 'storyChapter', loadStory);
  loadStory();
}

async function loadStory() {
  const proj = $('#storyProject').value;
  if (!proj) return;
  const ch = $('#storyChapter').value || '1';
  $('#storyMeta').textContent = '加载中...';
  try {
    const r = await fetch(`/api/projects/${encodeURIComponent(proj)}/${ch}/story`);
    const d = await r.json();
    const body = $('#storyBody');
    body.innerHTML = '';
    const shots = d.shots || {};
    const keys = Object.keys(shots).sort();
    if (!keys.length) {
      $('#storyMeta').textContent = d.exists
        ? '状态文件存在但没有记录'
        : '还没有剧情状态。跑一次出图后会自动生成。';
      return;
    }
    keys.forEach(k => {
      const s = shots[k];
      const chars = s.characters || {};
      Object.keys(chars).forEach(cn => {
        const st = chars[cn] || {};
        const tr = document.createElement('tr');
        tr.innerHTML = `<td>${k}</td><td>${s.scene || ''}</td>
          <td>${cn}</td><td>${st.clothing || ''}</td>
          <td>${(st.wounds || []).join('、')}</td>
          <td>${(st.dirt || []).join('、')}</td>
          <td>${st.hair_state || ''}</td><td>${s.light || ''}</td>`;
        body.appendChild(tr);
      });
    });
    $('#storyMeta').textContent = `共 ${keys.length} 镜有记录`;
  } catch (e) {
    $('#storyMeta').textContent = '加载失败：' + e;
  }
}

async function inheritStory() {
  const proj = $('#storyProject').value;
  const ch = $('#storyChapter').value || '1';
  const chars = $('#storyInheritChars').value;
  if (!proj) return;
  try {
    const r = await fetch(`/api/projects/${encodeURIComponent(proj)}/${ch}/story/inherit?chars=${encodeURIComponent(chars)}`);
    const d = await r.json();
    let out = d.inherit || '（无，可能是第一镜）';
    if (d.warnings && d.warnings.length) {
      out += '\\n\\n警告：\\n' + d.warnings.join('\\n');
    }
    $('#storyInheritOut').textContent = out;
  } catch (e) {
    $('#storyInheritOut').textContent = '失败：' + e;
  }
}

async function resetStory() {
  const proj = $('#storyProject').value;
  const ch = $('#storyChapter').value || '1';
  if (!proj) return;
  if (!confirm('确定清除这一集的剧情状态？')) return;
  try {
    await fetch(`/api/projects/${encodeURIComponent(proj)}/${ch}/story`,
                { method: 'DELETE' });
    loadStory();
  } catch (e) { alert('失败：' + e); }
}

/* ================= 质量审核 ================= */
async function initAudit() {
  const sel = $('#auditProject');
  if (!sel.options.length) {
    try {
      const r = await fetch('/api/projects');
      const d = await r.json();
      (d.projects || d || []).forEach(p => {
        const name = typeof p === 'string' ? p : p.name;
        sel.add(new Option(name, name));
      });
    } catch (e) { console.warn(e); }
  }
  fillChapterSelect('auditProject', 'auditChapter', loadAuditLast);
  loadAuditLast();
}

async function runAudit() {
  const proj = $('#auditProject').value;
  const ch = $('#auditChapter').value || '1';
  const mode = $('#auditMode').value;
  const cutoff = parseFloat($('#auditCutoff').value) || 0;
  if (!proj) return;
  $('#auditMeta').textContent = '审核中...';
  try {
    const r = await fetch(
      `/api/projects/${encodeURIComponent(proj)}/${ch}/audit?mode=${mode}&cutoff=${cutoff}`,
      { method: 'POST' });
    const d = await r.json();
    renderAudit(d);
  } catch (e) {
    $('#auditMeta').textContent = '失败：' + e;
  }
}

async function loadAuditLast() {
  const proj = $('#auditProject').value;
  const ch = $('#auditChapter').value || '1';
  if (!proj) return;
  try {
    const r = await fetch(`/api/projects/${encodeURIComponent(proj)}/${ch}/audit`);
    const d = await r.json();
    if (!d.exists) {
      $('#auditMeta').textContent = '还没有审核结果，点「开始审核」跑一次。';
      $('#auditBody').innerHTML = '';
      return;
    }
    renderAudit({ report: d, summary: '' });
  } catch (e) {
    $('#auditMeta').textContent = '读取失败：' + e;
  }
}

function renderAudit(d) {
  const rep = d.report || {};
  const shots = rep.shots || [];
  const body = $('#auditBody');
  body.innerHTML = '';
  const st = rep.stats || {};
  $('#auditMeta').textContent =
    `OK: ${st.OK || 0}   WARN: ${st.WARN || 0}   FAIL: ${st.FAIL || 0}`;
  shots.forEach(s => {
    const tr = document.createElement('tr');
    const lv = s.level || '';
    const color = lv === 'FAIL' ? '#e5484d' : (lv === 'WARN' ? '#f5a623' : '#2f9e44');
    tr.innerHTML = `<td>${s.shot_id || s.id || ''}</td>
      <td style="color:${color};font-weight:600">${lv}</td>
      <td>${(s.scores?.median ?? '-')}</td>
      <td>${(s.scores?.worst ?? '-')}</td>
      <td>${(s.notes || []).join('；')}</td>`;
    body.appendChild(tr);
  });
}

/* 通用：按项目选择填集数下拉 */
async function fillChapterSelect(projSel, chSel, onChange) {
  const p = $(projSel);
  const c = $(chSel);
  if (!p.options.length) return;
  if (!p.dataset.bound) {
    p.dataset.bound = '1';
    p.addEventListener('change', () => fillChapterSelect(projSel, chSel, onChange));
  }
  const proj = p.value;
  try {
    const r = await fetch('/api/projects/' + encodeURIComponent(proj));
    const d = await r.json();
    const chs = d.chapters || [];
    const cur = c.value;
    c.innerHTML = '';
    (chs.length ? chs : [1]).forEach(n => {
      const num = typeof n === 'number' ? n : (n.chapter || n.index || 1);
      c.add(new Option('第 ' + num + ' 集', num));
    });
    if (cur) c.value = cur;
  } catch (e) { console.warn(e); }
  if (!c.dataset.bound) {
    c.dataset.bound = '1';
    if (onChange) c.addEventListener('change', onChange);
  }
}

/* 绑定按钮 */
document.addEventListener('DOMContentLoaded', () => {
  const b1 = $('#btnStoryReload'); if (b1) b1.onclick = loadStory;
  const b2 = $('#btnStoryReset'); if (b2) b2.onclick = resetStory;
  const b3 = $('#btnStoryInherit'); if (b3) b3.onclick = inheritStory;
  const b4 = $('#btnAuditRun'); if (b4) b4.onclick = runAudit;
  const b5 = $('#btnAuditLoad'); if (b5) b5.onclick = loadAuditLast;
});

'''

marker = 'function show(v) {'
assert marker in c, "show() 未找到"
c = c.replace(marker, js_fns + marker, 1)

io.open(HTML, 'w', encoding='utf-8').write(c)
print('已修改 index.html')
print('  原长度: %d' % len(orig))
print('  新长度: %d' % len(c))
print('  新增: %d 字符' % (len(c) - len(orig)))
