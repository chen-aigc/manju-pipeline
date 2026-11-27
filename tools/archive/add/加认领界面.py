# -*- coding: utf-8 -*-
"""素材页加「待确认认领」界面。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
html = io.open(P, encoding='utf-8').read()

# 1. 在整理结果区后面加认领面板
OLD = '''      <div id="packResult" class="hide"'''

NEW = '''      <div id="pendingPanel" class="hide"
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

      <div id="packResult" class="hide"'''

if OLD in html:
    html = html.replace(OLD, NEW, 1)
    print("OK 认领面板已插入")
else:
    print("MISS 面板 anchor")

# 2. JS
ANCHOR = '/* ---------------- 整理人工素材 ---------------- */'

JS = r'''/* ---------------- 待确认素材认领 ---------------- */
async function loadPending() {
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value;
  if (!proj) return;

  const panel = $('#pendingPanel');
  const list = $('#pendingList');

  try {
    const r = await api('/api/manual/pending?project='
      + encodeURIComponent(proj) + '&chapter=' + (Number(ch) || 1));

    if (!r.count) {
      panel.classList.add('hide');
      return;
    }

    panel.classList.remove('hide');
    $('#pendingCount').textContent = '（' + r.count + ' 个，共 '
      + r.total_shots + ' 个已知镜头）';

    /* 生成镜号下拉选项 */
    let opts = '<option value="">选镜号…</option>';
    for (let i = 1; i <= Math.max(r.total_shots, 40); i++) {
      opts += '<option value="' + i + '">镜 ' + i + '</option>';
    }

    list.innerHTML = r.items.map(function (item, i) {
      const thumbUrl = '/api/manual/pending/file?project='
        + encodeURIComponent(proj) + '&chapter=' + (Number(ch) || 1)
        + '&file=' + encodeURIComponent(item.file);

      let suggestText = '';
      if (item.suggest) {
        suggestText = '<span style="color:#1a7f37;font-size:12px;">'
          + '推荐镜 ' + item.suggest + '（相似度 ' + item.similarity + '）'
          + '</span>';
      } else {
        suggestText = '<span class="muted" style="font-size:12px;">无法推荐</span>';
      }

      const kindLabel = item.kind === 'image' ? '图'
        : item.kind === 'video' ? '视频' : '音频';

      return '<div style="display:flex;gap:12px;align-items:center;'
        + 'padding:10px;border-top:1px solid #f0d8d8;">'
        + '<div style="flex:0 0 60px;height:80px;background:#eee;'
        + 'border-radius:6px;overflow:hidden;display:flex;'
        + 'align-items:center;justify-content:center;font-size:11px;'
        + 'color:#999;">'
        + (item.kind === 'image'
           ? '<img src="' + thumbUrl + '" style="width:100%;height:100%;object-fit:cover;">'
           : kindLabel)
        + '</div>'
        + '<div style="flex:1;">'
        + '<div style="font-size:13px;font-weight:500;">' + item.file + '</div>'
        + '<div style="margin-top:4px;">' + suggestText + '</div>'
        + '</div>'
        + '<div style="display:flex;gap:6px;align-items:center;">'
        + '<select class="pnd-shot" data-idx="' + i + '"'
        + ' style="padding:5px 8px;border:1px solid #d8dee6;'
        + 'border-radius:6px;font-size:12px;">' + opts + '</select>'
        + '<input class="pnd-line" data-idx="' + i + '" type="number"'
        + ' value="1" min="1" max="20" title="第几句（仅音频用）"'
        + ' style="width:48px;padding:5px;border:1px solid #d8dee6;'
        + 'border-radius:6px;font-size:12px;' + (item.kind === 'audio' ? '' : 'display:none;') + '">'
        + '<button class="ghost pnd-ok" data-idx="' + i + '"'
        + ' style="font-size:12px;padding:5px 10px;">认领</button>'
        + '</div></div>';
    }).join('');

    /* 预选推荐值 */
    r.items.forEach(function (item, i) {
      if (item.suggest) {
        const sel = list.querySelector('.pnd-shot[data-idx="' + i + '"]');
        if (sel) sel.value = String(item.suggest);
      }
    });

    /* 绑定认领 */
    list.querySelectorAll('.pnd-ok').forEach(function (btn) {
      btn.onclick = async function () {
        const i = Number(btn.dataset.idx);
        const item = r.items[i];
        const sel = list.querySelector('.pnd-shot[data-idx="' + i + '"]');
        const lineEl = list.querySelector('.pnd-line[data-idx="' + i + '"]');

        if (!sel.value) { toast('先选镜号'); return; }

        btn.disabled = true;
        try {
          const res = await api('/api/manual/claim', {
            method: 'POST',
            body: JSON.stringify({
              project: proj,
              chapter: Number(ch) || 1,
              file: item.file,
              shot: Number(sel.value),
              line: Number(lineEl.value) || 1
            })
          });
          toast('已认领 → ' + res.rel);
          loadPending();
          if (typeof loadAssets === 'function') {
            try { loadAssets(); } catch (e) { /* 忽略 */ }
          }
        } catch (e) {
          toast('认领失败：' + e.message);
          btn.disabled = false;
        }
      };
    });

  } catch (e) {
    panel.classList.add('hide');
  }
}

$('#btnPendingReload').onclick = loadPending;

$('#btnPendingClear').onclick = async function () {
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value;
  if (!proj) return;
  if (!confirm('把 _待确认 里的文件全部移进回收站？')) return;

  try {
    const r = await api('/api/manual/pending/clear', {
      method: 'POST',
      body: JSON.stringify({
        project: proj,
        chapter: Number(ch) || 1
      })
    });
    toast('已清理 ' + (r.deleted || 0) + ' 个文件（在回收站）');
    loadPending();
  } catch (e) {
    toast('清理失败：' + e.message);
  }
};

'''

if ANCHOR in html:
    html = html.replace(ANCHOR, JS + ANCHOR, 1)
    print("OK JS 已插入")
else:
    print("MISS JS anchor")

# 3. 进素材页时自动加载待确认
OLD3 = "  if (v === 'assets') initAssets();"
NEW3 = "  if (v === 'assets') { initAssets(); setTimeout(loadPending, 600); }"
if OLD3 in html:
    html = html.replace(OLD3, NEW3, 1)
    print("OK show() 已挂载")
else:
    print("MISS show anchor")

io.open(P, 'w', encoding='utf-8').write(html)
print("文件: %.0f KB" % (len(html) / 1024))
