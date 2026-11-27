# -*- coding: utf-8 -*-
"""在素材页加「导出素材包」按钮。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
html = io.open(P, encoding='utf-8').read()

# 1. 在「刷新」按钮旁边加导出按钮
OLD = '''        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnAstReload">刷新</button>
          <label style="display:flex;align-items:center;gap:6px;font-size:13px">
            <input type="checkbox" id="astOnlyProblem"> 只看缺失
          </label>
        </div>'''

NEW = '''        <div style="display:flex;align-items:flex-end;gap:8px;">
          <button class="ghost" id="btnAstReload">刷新</button>
          <button id="btnExportPack" title="整理成标准化素材包，可交给剪辑团队">导出素材包</button>
          <label style="display:flex;align-items:center;gap:6px;font-size:13px">
            <input type="checkbox" id="astOnlyProblem"> 只看缺失
          </label>
        </div>'''

if OLD in html:
    html = html.replace(OLD, NEW, 1)
    print("OK 按钮已插入")
else:
    print("MISS 按钮 anchor 不匹配")

# 2. 导出结果区域
OLD2 = '''      <p class="muted" id="astMeta"></p>
    </div>'''

NEW2 = '''      <p class="muted" id="astMeta"></p>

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
    </div>'''

if OLD2 in html:
    html = html.replace(OLD2, NEW2, 1)
    print("OK 结果区已插入")
else:
    print("MISS 结果区 anchor 不匹配")

# 3. JS 逻辑
ANCHOR = '/* ---------------- 用量统计 ---------------- */'

JS = r'''/* ---------------- 导出素材包 ---------------- */
$('#btnExportPack').onclick = async function () {
  const btn = this;
  const proj = $('#astProject').value;
  const ch = $('#astChapter').value;

  if (!proj) { toast('请先选项目'); return; }

  const box = $('#packResult');
  const detail = $('#packDetail');
  const dl = $('#packDownload');

  btn.disabled = true;
  btn.textContent = '导出中…';
  box.classList.remove('hide');
  detail.textContent = '正在整理素材，可能需要十几秒（素材大的话更久）…';
  dl.style.display = 'none';

  try {
    const r = await api('/api/pack/export', {
      method: 'POST',
      body: JSON.stringify({
        project: proj,
        chapter: Number(ch) || 1,
        with_video: true,
        zip: true
      })
    });

    if (!r.ok) {
      detail.innerHTML = '<span style="color:#e5484d">导出失败：'
        + (r.error || '未知错误') + '</span>';
      return;
    }

    var lines = [];
    lines.push('镜头：<b>' + r.shots + '</b> 个');
    lines.push('分镜图：<b>' + r.images + '</b> 张');
    lines.push('视频片段：<b>' + r.videos + '</b> 段');
    lines.push('配音：<b>' + r.audio + '</b> 条');

    if (r.warnings && r.warnings.length) {
      lines.push('<span style="color:#b8860b">警告：'
        + r.warnings.slice(0, 5).join('；') + '</span>');
    }

    lines.push('');
    lines.push('<span class="muted" style="font-size:12px">目录：'
      + r.pack_dir + '</span>');

    detail.innerHTML = lines.join('<br>');

    if (r.zip_path) {
      dl.href = '/api/pack/download/' + encodeURIComponent(proj)
        + '/' + (Number(ch) || 1);
      dl.style.display = 'inline-block';
    }

    toast('素材包已生成');
  } catch (e) {
    detail.innerHTML = '<span style="color:#e5484d">导出失败：'
      + e.message + '</span>';
  } finally {
    btn.disabled = false;
    btn.textContent = '导出素材包';
  }
};

'''

if ANCHOR in html:
    html = html.replace(ANCHOR, JS + ANCHOR, 1)
    print("OK JS 已插入")
else:
    print("MISS JS anchor 不匹配")

io.open(P, 'w', encoding='utf-8').write(html)
print("文件: %.0f KB" % (len(html) / 1024))
