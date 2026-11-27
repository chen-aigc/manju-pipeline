# -*- coding: utf-8 -*-
"""给 Web 加素材页（含批量操作和更换）。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

# ---------- 1. nav 加按钮 ----------
old_nav = '''      <button data-view="versions">版本</button>'''
new_nav = '''      <button data-view="assets">素材</button>
      <button data-view="versions">版本</button>'''
assert old_nav in c
c = c.replace(old_nav, new_nav, 1)

# ---------- 2. 素材页 ----------
settings_start = c.index('<section id="view-settings"')

assets_section = '''  <!-- ============ 素材资产 ============ -->
  <section id="view-assets" class="hide">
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
          <label style="display:flex;align-items:center;gap:6px;font-size:13px">
            <input type="checkbox" id="astOnlyProblem"> 只看缺失
          </label>
        </div>
      </div>
      <p class="muted" id="astMeta"></p>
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

'''

c = c[:settings_start] + assets_section + c[settings_start:]

# ---------- 3. show() 加分支 ----------
old_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','versions','snapshots','resources','users','settings'].forEach(k => {"""
new_show = """  ['home','job','chapter','memory','logs','monitor','story','audit','assets','versions','snapshots','resources','users','settings'].forEach(k => {"""
assert old_show in c
c = c.replace(old_show, new_show, 1)

old_show2 = """  if (v === 'versions') initVersions();"""
new_show2 = """  if (v === 'assets') initAssets();
  if (v === 'versions') initVersions();"""
assert old_show2 in c
c = c.replace(old_show2, new_show2, 1)

# ---------- 4. JS ----------
js = '''
/* ================= 素材资产 ================= */
let AST = { data: null, selected: new Set(), currentShot: null };

async function initAssets() {
  await fillProjectSelect('astProject', () => initAssets());
  await fillChapterSelect('astProject', 'astChapter', loadAssets);

  const b1 = $('#btnAstReload');
  if (b1 && !b1.dataset.bound) { b1.dataset.bound='1'; b1.onclick = loadAssets; }

  const chk = $('#astOnlyProblem');
  if (chk && !chk.dataset.bound) { chk.dataset.bound='1'; chk.onchange = renderAssets; }

  const selAll = $('#astSelectAll');
  if (selAll && !selAll.dataset.bound) {
    selAll.dataset.bound='1';
    selAll.onchange = (e) => {
      const items = filteredAssets();
      AST.selected.clear();
      if (e.target.checked) items.forEach(x => AST.selected.add(x.index));
      renderAssets();
    };
  }

  const b2 = $('#btnBatchPreview');
  if (b2 && !b2.dataset.bound) { b2.dataset.bound='1'; b2.onclick = previewBatch; }
  const b3 = $('#btnBatchExec');
  if (b3 && !b3.dataset.bound) { b3.dataset.bound='1'; b3.onclick = executeBatch; }
  const b4 = $('#btnBatchClear');
  if (b4 && !b4.dataset.bound) { b4.dataset.bound='1'; b4.onclick = () => { AST.selected.clear(); renderAssets(); }; }
  const b5 = $('#btnReplace');
  if (b5 && !b5.dataset.bound) { b5.dataset.bound='1'; b5.onclick = replaceAsset; }

  await loadAssets();
}

async function loadAssets() {
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value || '1';
  if (!proj) return;
  $('#astMeta').textContent = '加载中...';
  try {
    const r = await fetch(`/api/assets/${encodeURIComponent(proj)}/${ch}`,
                          { headers: authHeaders() });
    const d = await r.json();
    AST.data = d;
    AST.selected.clear();
    $('#astMeta').textContent =
      `共 ${d.summary.total} 镜　·　有静帧 ${d.summary.with_still}　·　` +
      `有视频 ${d.summary.with_video}　·　缺失 ${d.summary.missing}　·　` +
      `完整度 ${d.summary.complete_pct}%`;
    renderAssets();
  } catch (e) {
    $('#astMeta').textContent = '加载失败：' + e;
  }
}

function filteredAssets() {
  if (!AST.data) return [];
  const only = $('#astOnlyProblem')?.checked;
  const items = AST.data.shots || [];
  return only ? items.filter(x => x.status !== 'ok') : items;
}

function renderAssets() {
  const body = $('#astBody');
  if (!body) return;
  body.innerHTML = '';
  const items = filteredAssets();

  for (const x of items) {
    const tr = document.createElement('tr');
    const checked = AST.selected.has(x.index) ? 'checked' : '';
    const hasStill = !!x.files.still;
    const hasVid = !!x.files.video;
    const nAudio = (x.files.audio || []).length;
    const nVar = x.files.still?.variants || 0;

    let statusColor = '#2f9e44';
    if (x.status === 'missing') statusColor = '#e5484d';
    else if (x.status === 'partial') statusColor = '#f5a623';

    tr.innerHTML = `
      <td><input type="checkbox" ${checked} data-idx="${x.index}"></td>
      <td><b>${x.index}</b></td>
      <td class="muted" style="font-size:11px">${x.shot_type || ''}</td>
      <td style="font-size:11px">${(x.characters || []).join('、')}</td>
      <td class="muted" style="font-size:11px">${x.scene || ''}</td>
      <td>${hasStill ? '✅' : '—'}</td>
      <td>${hasVid ? '✅' : '—'}</td>
      <td>${nAudio ? nAudio + ' 条' : '—'}</td>
      <td>${nVar ? nVar : '—'}</td>
      <td style="color:${statusColor};font-size:11px">${x.status}</td>
      <td><button class="ghost" style="padding:2px 8px;font-size:12px"
              data-detail="${x.index}">详情</button></td>`;
    body.appendChild(tr);
  }

  // 绑事件
  body.querySelectorAll('input[type=checkbox][data-idx]').forEach(cb => {
    cb.onchange = (e) => {
      const idx = Number(e.target.dataset.idx);
      if (e.target.checked) AST.selected.add(idx);
      else AST.selected.delete(idx);
      updateBatchBar();
    };
  });
  body.querySelectorAll('button[data-detail]').forEach(btn => {
    btn.onclick = () => showShotDetail(Number(btn.dataset.detail));
  });

  updateBatchBar();
}

function updateBatchBar() {
  const bar = $('#batchBar');
  const n = AST.selected.size;
  if (!bar) return;
  bar.style.display = n > 0 ? '' : 'none';
  $('#batchCount').textContent = n;
  const list = Array.from(AST.selected).sort((a, b) => a - b);
  const text = list.length > 15
    ? list.slice(0, 15).join(', ') + ` ... 等 ${list.length} 个`
    : list.join(', ');
  $('#batchList').textContent = text ? '：' + text : '';
}

async function previewBatch() {
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value || '1';
  const op = $('#batchOp').value;
  const shots = Array.from(AST.selected).sort((a, b) => a - b);
  const ver = $('#batchVersion').value.trim();
  const extra = ver ? { version: ver } : {};

  try {
    const r = await fetch(`/api/batch/${encodeURIComponent(proj)}/${ch}/preview`, {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify({ op: op, shots: shots, extra: extra }),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '预览失败'); return; }

    let msg = `批量操作：${d.op_desc}\n\n影响 ${d.count} 个镜头`;
    if (d.total_size_mb) msg += `\n将释放 ${d.total_size_mb} MB`;
    msg += `\n\n镜头：${(d.items || []).map(x => x.index).join(', ')}`;
    alert(msg);
  } catch (e) { alert('预览失败：' + e); }
}

async function executeBatch() {
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value || '1';
  const op = $('#batchOp').value;
  const shots = Array.from(AST.selected).sort((a, b) => a - b);
  const ver = $('#batchVersion').value.trim();
  const extra = ver ? { version: ver } : {};

  if (!shots.length) { alert('请先选择镜头'); return; }

  let confirmToken = null;

  // 删除操作需要确认
  if (op === 'delete') {
    const params = { project: proj, chapter: Number(ch), shots: shots };
    const ok = await requestConfirm('batch.delete', params);
    if (!ok) return;
    confirmToken = CONFIRM.token;
  } else {
    const opName = $('#batchOp').selectedOptions[0].text;
    if (!confirm(`确认对 ${shots.length} 个镜头执行「${opName}」？`)) return;
  }

  const body = { op: op, shots: shots, extra: extra };
  if (confirmToken) body.confirm_token = confirmToken;

  try {
    const r = await fetch(`/api/batch/${encodeURIComponent(proj)}/${ch}/execute`, {
      method: 'POST',
      headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
      body: JSON.stringify(body),
    });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '执行失败'); return; }

    let msg = `完成\n\n成功 ${(d.success || []).length} 个`;
    if ((d.failed || []).length) msg += `\n失败 ${d.failed.length} 个`;
    if (d.freed_mb) msg += `\n释放 ${d.freed_mb} MB`;
    alert(msg);

    AST.selected.clear();
    loadAssets();
  } catch (e) { alert('执行失败：' + e); }
}

async function showShotDetail(idx) {
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value || '1';
  AST.currentShot = idx;

  try {
    const r = await fetch(
      `/api/assets/${encodeURIComponent(proj)}/${ch}/shot_${String(idx).padStart(3, '0')}`,
      { headers: authHeaders() });
    const d = await r.json();

    $('#shotDetail').style.display = '';

    if (!d.exists || !d.shot) {
      $('#shotDetailTitle').textContent = `镜头 ${idx} — 不存在`;
      $('#shotPreview').innerHTML = '<span class="muted">还没有素材</span>';
      $('#shotInfo').innerHTML = '';
      $('#shotVariants').innerHTML = '';
      return;
    }

    const s = d.shot;
    $('#shotDetailTitle').textContent =
      `镜头 ${idx} — ${s.shot_type || ''} — ${s.scene || ''}`;

    // 预览
    if (s.files.still && s.files.still.path) {
      const rel = encodeURIComponent(
        s.files.still.path.split('projects')[1].replace(/\\\\/g, '/').replace(/^\\//, '')
      );
      $('#shotPreview').innerHTML =
        `<img src="/media/${rel}" style="max-width:100%;max-height:380px;border-radius:4px">`;
    } else {
      $('#shotPreview').innerHTML = '<span class="muted">无静帧</span>';
    }

    // 信息
    let info = '';
    info += `<div><b>人物</b>：${(s.characters || []).join('、') || '-'}</div>`;
    info += `<div><b>动作</b>：${s.act || '-'}</div>`;
    info += `<div><b>旁白</b>：${s.narration || '-'}</div>`;
    if (s.story_state && s.story_state.characters) {
      info += `<div style="margin-top:8px"><b>剧情状态</b>：</div>`;
      for (const [name, st] of Object.entries(s.story_state.characters)) {
        info += `<div style="font-size:11px;margin-left:12px">${name}：`;
        if (st.clothing) info += `服装=${st.clothing} `;
        if (st.wounds && st.wounds.length) info += `伤=${st.wounds.join(',')} `;
        if (st.emotion) info += `情绪=${st.emotion}`;
        info += `</div>`;
      }
    }
    if (s.consistency) {
      info += `<div style="margin-top:8px"><b>一致性</b>：${s.consistency.level}`;
      if (s.consistency.scores) {
        info += ` (median=${s.consistency.scores.median})`;
      }
      info += `</div>`;
    }
    if (s.files.still) {
      info += `<div style="margin-top:8px"><b>静帧</b>：${s.files.still.name} `;
      info += `(${Math.round(s.files.still.size/1024)} KB, ${s.files.still.mtime})</div>`;
    }
    if (s.files.video) {
      info += `<div><b>视频</b>：${s.files.video.name} `;
      info += `(${Math.round(s.files.video.size/1024)} KB)</div>`;
    }
    $('#shotInfo').innerHTML = info;

    // 变体列表
    const vb = $('#shotVariants');
    vb.innerHTML = '';
    const variants = d.variants || [];
    if (!variants.length) {
      vb.innerHTML = '<tr><td colspan="6" class="muted">没有变体记录</td></tr>';
    } else {
      for (const v of variants) {
        const isChosen = d.chosen === v.version;
        const tr = document.createElement('tr');
        if (isChosen) tr.style.background = '#f0f9ff';
        tr.innerHTML = `
          <td><b>${v.version}</b>${isChosen ? ' ✓' : ''}</td>
          <td>${v.seed ?? '-'}</td>
          <td>${Math.round((v.size||0)/1024)} KB</td>
          <td class="muted" style="font-size:11px">${(v.ts||'').slice(5,16)}</td>
          <td>${isChosen ? '当前' : ''}</td>
          <td>${isChosen ? '' : `<button class="ghost" style="padding:2px 8px;font-size:12px"
                data-restore="${v.version}">还原</button>`}</td>`;
        vb.appendChild(tr);
      }
      vb.querySelectorAll('button[data-restore]').forEach(btn => {
        btn.onclick = () => restoreVariant(idx, btn.dataset.restore);
      });
    }
  } catch (e) {
    alert('加载详情失败：' + e);
  }
}

async function restoreVariant(idx, version) {
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value || '1';
  const kind = $('#replaceKind').value;
  try {
    const r = await fetch(
      `/api/assets/${encodeURIComponent(proj)}/${ch}/shot_${String(idx).padStart(3,'0')}/restore`,
      {
        method: 'POST',
        headers: Object.assign({ 'Content-Type': 'application/json' }, authHeaders()),
        body: JSON.stringify({ version: version, kind: kind }),
      });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '还原失败'); return; }
    alert(d.msg || '已还原');
    showShotDetail(idx);
    loadAssets();
  } catch (e) { alert('还原失败：' + e); }
}

async function replaceAsset() {
  const idx = AST.currentShot;
  if (!idx) { alert('请先打开某个镜头的详情'); return; }
  const fileInput = $('#replaceFile');
  if (!fileInput.files || !fileInput.files.length) {
    alert('请选择文件'); return;
  }

  const proj = $('#astProject').value;
  const ch = $('#astChapter').value || '1';
  const kind = $('#replaceKind').value;

  const form = new FormData();
  form.append('file', fileInput.files[0]);

  if (!confirm(`确认用「${fileInput.files[0].name}」替换镜头 ${idx} 的${kind === 'image' ? '静帧' : '视频'}？\n\n旧版会自动备份。`)) return;

  try {
    const r = await fetch(
      `/api/assets/${encodeURIComponent(proj)}/${ch}/shot_${String(idx).padStart(3,'0')}/upload?kind=${kind}`,
      { method: 'POST', headers: AUTH.token ? { Authorization: 'Bearer ' + AUTH.token } : {}, body: form });
    const d = await r.json();
    if (!r.ok) { alert(d.detail || '替换失败'); return; }
    alert('替换成功');
    fileInput.value = '';
    showShotDetail(idx);
    loadAssets();
  } catch (e) { alert('替换失败：' + e); }
}

'''

marker = '/* ================= 快照管理 ================= */'
assert marker in c
c = c.replace(marker, js + marker, 1)

io.open(HTML, 'w', encoding='utf-8').write(c)
print('已修改 index.html')
print('  原长度: %d' % orig)
print('  新长度: %d' % len(c))
print('  新增: %d 字符' % (len(c) - orig))
