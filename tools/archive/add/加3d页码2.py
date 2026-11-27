# -*- coding: utf-8 -*-
"""给 3D / 电台页面加 JS 逻辑。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)

JS = r'''
/* ================= 3D 场景 ================= */
let D3 = { scenes: [], renderers: [], loaded: false };

async function initExt3D() {
  const b = $('#btnD3Reload');
  if (b && !b.dataset.bound) { b.dataset.bound='1'; b.onclick = load3DScenes; }

  const r = $('#btnD3Render');
  if (r && !r.dataset.bound) { r.dataset.bound='1'; r.onclick = () => doRender3D(false); }

  const p = $('#btnD3Preview');
  if (p && !p.dataset.bound) { p.dataset.bound='1'; p.onclick = () => doRender3D(true); }

  await load3DScenes();
}

async function load3DScenes() {
  $('#d3Meta').textContent = '加载中...';
  try {
    const d = await api('/api/3d/scenes');
    D3.scenes = d.scenes || [];
    D3.renderers = d.renderers || [];

    // 渲染器下拉
    const rs = $('#d3Renderer');
    rs.innerHTML = D3.renderers.map(r =>
      `<option value="${r.name}" ${r.available ? '' : 'disabled'}>
        ${r.name}${r.available ? '' : '（不可用）'}
      </option>`).join('');

    // 场景下拉
    const ss = $('#d3Scene');
    if (D3.scenes.length) {
      ss.innerHTML = D3.scenes.map(s =>
        `<option value="${s.path}">${s.name}（${s.size_mb || 0} MB）</option>`
      ).join('');
    } else {
      ss.innerHTML = '<option value="">（没有 .blend 场景）</option>';
    }

    // 引擎选项（按渲染器实际支持）
    const avail = D3.renderers.filter(r => r.available);
    const engines = avail.length && avail[0].engines ? avail[0].engines : [];
    if (engines.length) {
      const es = $('#d3Engine');
      es.innerHTML = engines.map(e =>
        `<option value="${e}">${e}</option>`).join('');
    }

    const ok = d.available;
    $('#d3Meta').textContent = ok
      ? `3D 可用 · ${D3.scenes.length} 个场景 · ${avail.length}/${D3.renderers.length} 个渲染器`
      : `⚠️ ${d.note || '3D 不可用'}`;
    $('#d3Meta').style.color = ok ? '' : '#e5484d';

  } catch (e) {
    $('#d3Meta').textContent = '加载失败：' + e;
  }
}

function parseD3Keys(text) {
  const keys = [];
  for (const line of (text || '').split('\n')) {
    const t = line.trim();
    if (!t || t.startsWith('#')) continue;
    const parts = t.split(',').map(x => parseFloat(x.trim()));
    if (parts.length < 4) continue;
    const [frame, x, y, z, rx, ry, lens] = parts;
    keys.push({
      frame: Math.round(frame) || 0,
      location: [x, y, z],
      rotation: [rx || 0, ry || 0, 0],
      lens: lens || 50,
    });
  }
  return keys;
}

async function doRender3D(dryRun) {
  const scenePath = $('#d3Scene').value;
  if (!scenePath) { alert('请先选择场景'); return; }

  const dur = Number($('#d3Dur').value) || 3;
  const fps = Number($('#d3Fps').value) || 24;
  const keys = parseD3Keys($('#d3Keys').value);

  const payload = {
    project: '断剑月白',
    chapter: 1,
    out_name: 'web_' + Date.now(),
    scene_path: scenePath,
    scene_name: ($('#d3Scene').selectedOptions[0] || {}).text || 'scene',
    camera: {
      fps: fps,
      duration_sec: dur,
      keyframes: keys.length ? keys : [{ frame: 0, location: [0, -5, 3],
                                         rotation: [70, 0, 0], lens: 50 }],
    },
    spec: {
      width: Number($('#d3W').value) || 1080,
      height: Number($('#d3H').value) || 1920,
      fps: fps,
      samples: Number($('#d3Samples').value) || 16,
      engine: $('#d3Engine').value,
      transparent: $('#d3Alpha').value === '1',
    },
    dry_run: dryRun,
  };

  const btn = dryRun ? $('#btnD3Preview') : $('#btnD3Render');
  btn.disabled = true;
  $('#d3Hint').textContent = dryRun ? '预检中...' : '渲染中，可能要几十秒...';

  try {
    const d = await api('/api/3d/render', {
      method: 'POST', body: JSON.stringify(payload),
    });

    if (dryRun) {
      alert(`预检通过\n\n帧数：${d.frames}\n分辨率：${d.resolution}\n引擎：${d.engine}`);
      $('#d3Hint').textContent = '';
      return;
    }

    $('#d3Hint').textContent = '';
    $('#d3ResultPanel').style.display = '';
    $('#d3Result').innerHTML = `
      <div class="row" style="font-size:13px">
        <div>帧数：<b>${d.frames}</b></div>
        <div>时长：<b>${d.duration}</b> 秒</div>
        <div>引擎：<b>${(d.data||{}).engine || '-'}</b></div>
        <div>耗时：<b>${(d.data||{}).elapsed || '-'}</b> 秒</div>
      </div>
      <div class="muted" style="font-size:11px;margin-top:8px">
        ${d.frames_dir || ''}
      </div>`;

    // 预览帧
    const box = $('#d3Frames');
    box.innerHTML = '';
    if (d.frames_dir) {
      // 只显示前 8 帧（用 media 路由）
      const rel = d.frames_dir.split('projects')[1];
      if (rel) {
        const base = rel.replace(/\\/g, '/').replace(/^\//, '');
        for (let i = 0; i < Math.min(d.frames, 8); i++) {
          const img = document.createElement('img');
          img.src = `/media/${base}/frame_${String(i).padStart(4, '0')}.png`;
          img.style.cssText = 'width:64px;height:114px;object-fit:cover;border-radius:4px;border:1px solid #e2e8f0';
          img.onerror = () => { img.style.display = 'none'; };
          box.appendChild(img);
        }
      }
    }
  } catch (e) {
    alert('失败：' + e.message);
    $('#d3Hint').textContent = '';
  } finally {
    btn.disabled = false;
  }
}


/* ================= 电台 ================= */
let RD = { segments: [] };

async function initRadio() {
  const a = $('#btnRdAddSpeech');
  if (a && !a.dataset.bound) { a.dataset.bound='1'; a.onclick = () => addRdSeg('speech'); }

  const b = $('#btnRdAddSilence');
  if (b && !b.dataset.bound) { b.dataset.bound='1'; b.onclick = () => addRdSeg('silence'); }

  const r = $('#btnRdRender');
  if (r && !r.dataset.bound) { r.dataset.bound='1'; r.onclick = () => doRenderRadio(false); }

  const p = $('#btnRdPreview');
  if (p && !p.dataset.bound) { p.dataset.bound='1'; p.onclick = () => doRenderRadio(true); }

  // 加载渲染器
  try {
    const d = await api('/api/radio/providers');
    const s = $('#rdProvider');
    s.innerHTML = (d.providers || []).map(p =>
      `<option value="${p.name}" ${p.available ? '' : 'disabled'}>
        ${p.name}${p.available ? '' : '（不可用）'}
      </option>`).join('');
  } catch (e) {
    console.warn('加载电台渲染器失败', e);
  }

  // 默认加一段口播
  if (!RD.segments.length) addRdSeg('speech');
}

function addRdSeg(kind) {
  RD.segments.push({ kind, text: '', duration: kind === 'silence' ? 1.0 : 0 });
  renderRdSegments();
}

function renderRdSegments() {
  const box = $('#rdSegments');
  box.innerHTML = '';
  RD.segments.forEach((seg, i) => {
    const div = document.createElement('div');
    div.style.cssText = 'background:#f8f9fa;border-radius:6px;padding:10px;margin-bottom:8px;display:flex;gap:10px;align-items:flex-start';

    if (seg.kind === 'speech') {
      div.innerHTML = `
        <div style="flex:0 0 60px;font-size:11px;color:#718096;padding-top:6px">口播 ${i+1}</div>
        <textarea data-rdi="${i}" rows="2" style="flex:1;font-size:13px"
          placeholder="输入要说的话...">${seg.text}</textarea>
        <button class="ghost" data-rddel="${i}" style="padding:2px 8px;font-size:11px">删除</button>`;
    } else {
      div.innerHTML = `
        <div style="flex:0 0 60px;font-size:11px;color:#718096;padding-top:6px">静音 ${i+1}</div>
        <input data-rdi="${i}" type="number" value="${seg.duration}" min="0.1" step="0.1"
               style="flex:0 0 100px"><span class="muted" style="padding-top:6px;font-size:12px">秒</span>
        <div style="flex:1"></div>
        <button class="ghost" data-rddel="${i}" style="padding:2px 8px;font-size:11px">删除</button>`;
    }
    box.appendChild(div);
  });

  // 绑定输入
  box.querySelectorAll('[data-rdi]').forEach(el => {
    el.oninput = () => {
      const i = Number(el.dataset.rdi);
      if (RD.segments[i].kind === 'speech') {
        RD.segments[i].text = el.value;
      } else {
        RD.segments[i].duration = Number(el.value) || 1;
      }
      updateRdEstimate();
    };
  });
  box.querySelectorAll('[data-rddel]').forEach(el => {
    el.onclick = () => {
      RD.segments.splice(Number(el.dataset.rddel), 1);
      renderRdSegments();
    };
  });

  updateRdEstimate();
}

function updateRdEstimate() {
  let sec = 0;
  for (const s of RD.segments) {
    if (s.kind === 'speech') sec += (s.text || '').length / 4.0;
    else sec += s.duration || 0;
  }
  $('#rdEstimate').textContent =
    `${RD.segments.length} 段 · 预估 ${sec.toFixed(1)} 秒`;
}

async function doRenderRadio(dryRun) {
  const texts = RD.segments.filter(s => s.kind === 'speech' && s.text.trim());
  if (!texts.length) { alert('至少要有一段有文字的口播'); return; }

  const payload = {
    project: '断剑月白',
    chapter: 1,
    out_name: 'web_radio_' + Date.now(),
    script: {
      title: $('#rdTitle').value.trim() || '未命名电台',
      voice: $('#rdVoice').value,
      bgm: $('#rdBgm').value.trim(),
      bgm_volume: Number($('#rdBgmVol').value) || 0.25,
      segments: RD.segments.map(s => ({
        kind: s.kind,
        text: s.kind === 'speech' ? s.text : '',
        duration: s.kind === 'silence' ? s.duration : 0,
      })),
    },
    dry_run: dryRun,
  };

  const btn = dryRun ? $('#btnRdPreview') : $('#btnRdRender');
  btn.disabled = true;
  $('#rdHint').textContent = dryRun ? '预检中...' : '生成中，每段约 2 秒...';

  try {
    const d = await api('/api/radio/render', {
      method: 'POST', body: JSON.stringify(payload),
    });

    if (dryRun) {
      alert(`预检通过\n\n段落：${d.segments}\n预估时长：${d.estimated_duration} 秒`);
      $('#rdHint').textContent = '';
      return;
    }

    $('#rdHint').textContent = '';
    $('#rdResultPanel').style.display = '';
    $('#rdResult').innerHTML = `
      <div class="row" style="font-size:13px">
        <div>时长：<b>${d.duration}</b> 秒</div>
        <div>音频：<a href="#" onclick="return false">${(d.audio||'').split('\\').pop()}</a></div>
        <div>字幕：<b>${(d.subtitle||'').split('\\').pop()}</b></div>
      </div>
      <div class="muted" style="font-size:11px;margin-top:8px">
        ${d.audio || ''}
      </div>
      ${d.audio ? `<audio controls style="width:100%;margin-top:12px"
        src="/media/${(d.audio.split('projects')[1]||'').replace(/\\/g,'/').replace(/^\//,'')}">
      </audio>` : ''}`;

    // 字幕
    $('#rdSubtitle').textContent = (d.segments || [])
      .filter(s => s.kind === 'speech')
      .map(s => `[${s.start}s +${s.duration}s] ${s.text}`)
      .join('\n') || '（没有字幕）';

  } catch (e) {
    alert('生成失败：' + e.message);
    $('#rdHint').textContent = '';
  } finally {
    btn.disabled = false;
  }
}

'''

# 插在素材页 JS 之前
MARKER = '/* ================= 素材资产 ================= */'
if MARKER in c:
    c = c.replace(MARKER, JS + '\n' + MARKER, 1)
    print("✅ JS 已插入")
else:
    print("❌ 找不到锚点")

io.open(HTML, 'w', encoding='utf-8').write(c)
print("HTML: %d -> %d (%+d)" % (orig, len(c), len(c) - orig))
