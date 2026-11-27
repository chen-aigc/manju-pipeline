# -*- coding: utf-8 -*-
"""素材页加「整理人工素材」按钮。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
html = io.open(P, encoding='utf-8').read()

# 1. 按钮
OLD = '''          <button class="ghost" id="btnAstReload">刷新</button>
          <button id="btnExportPack" title="整理成标准化素材包，可交给剪辑团队">导出素材包</button>'''

NEW = '''          <button class="ghost" id="btnAstReload">刷新</button>
          <button class="ghost" id="btnOrganize" title="把 manual/_inbox 里的文件自动分类归档">整理人工素材</button>
          <button id="btnExportPack" title="整理成标准化素材包，可交给剪辑团队">导出素材包</button>'''

if OLD in html:
    html = html.replace(OLD, NEW, 1)
    print("OK 按钮已插入")
else:
    print("MISS 按钮 anchor")

# 2. 结果区（放在 packResult 后面）
OLD2 = '''      <div id="packResult" class="hide"'''

NEW2 = '''      <div id="organizeResult" class="hide"
        style="margin-top:16px;padding:14px;background:#fff8e6;
        border:1px solid #f0dca8;border-radius:10px;font-size:13px;">
        <b>人工素材整理</b>
        <div id="organizeDetail" style="margin-top:8px;line-height:1.8;"></div>
      </div>

      <div id="packResult" class="hide"'''

if OLD2 in html:
    html = html.replace(OLD2, NEW2, 1)
    print("OK 结果区已插入")
else:
    print("MISS 结果区 anchor")

# 3. JS
ANCHOR = '/* ---------------- 导出素材包 ---------------- */'

JS = r'''/* ---------------- 整理人工素材 ---------------- */
$('#btnOrganize').onclick = async function () {
  const btn = this;
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value;
  if (!proj) { toast('请先选项目'); return; }

  const box = $('#organizeResult');
  const detail = $('#organizeDetail');

  btn.disabled = true;
  btn.textContent = '整理中…';
  box.classList.remove('hide');
  detail.textContent = '正在扫描 _inbox…';

  try {
    /* 先查一下有多少文件 */
    const inbox = await api('/api/manual/inbox?project='
      + encodeURIComponent(proj) + '&chapter=' + (Number(ch) || 1));

    if (!inbox.exists || !inbox.count) {
      detail.innerHTML = '⚠️ <b>_inbox 是空的</b><br>'
        + '<span class="muted" style="font-size:12px">把文件拖进这个目录后重试：<br>'
        + inbox.path + '</span>';
      return;
    }

    const r = await api('/api/manual/organize', {
      method: 'POST',
      body: JSON.stringify({
        project: proj,
        chapter: Number(ch) || 1,
        dry: false
      })
    });

    let lines = [];
    lines.push('扫描到 <b>' + inbox.count + '</b> 个文件');
    lines.push('已归档：<b>' + (r.moved || 0) + '</b> 个');
    if (r.conflicts) {
      lines.push('重名改名：<b>' + r.conflicts + '</b> 个');
    }
    if (r.pending) {
      lines.push('<span style="color:#b8860b">待确认：<b>'
        + r.pending + '</b> 个（在 manual/_待确认/）</span>');
    }

    if (r.details && r.details.length) {
      lines.push('');
      lines.push('<span class="muted" style="font-size:12px">明细：</span>');
      lines.push('<div style="font-size:12px;max-height:200px;overflow:auto;'
        + 'margin-top:4px;font-family:monospace;">'
        + r.details.map(function (d) {
            return d.file + ' → ' + d.result;
          }).join('<br>')
        + '</div>');
    }

    detail.innerHTML = lines.join('<br>');
    toast('整理完成');

    /* 刷新素材列表 */
    if (typeof loadAssets === 'function') {
      try { loadAssets(); } catch (e) { /* 忽略 */ }
    }
  } catch (e) {
    detail.innerHTML = '<span style="color:#e5484d">整理失败：'
      + e.message + '</span>';
  } finally {
    btn.disabled = false;
    btn.textContent = '整理人工素材';
  }
};

'''

if ANCHOR in html:
    html = html.replace(ANCHOR, JS + ANCHOR, 1)
    print("OK JS 已插入")
else:
    print("MISS JS anchor")

io.open(P, 'w', encoding='utf-8').write(html)
print("文件: %.0f KB" % (len(html) / 1024))
