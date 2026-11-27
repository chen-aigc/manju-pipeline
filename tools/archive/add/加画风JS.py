# -*- coding: utf-8 -*-
"""往 index.html 里插入画风设置的 JS。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
html = io.open(P, encoding='utf-8').read()

anchor = '/* 一键体检 */'
if anchor not in html:
    print("❌ 找不到 anchor")
    sys.exit(1)

CODE = r'''/* ---------------- 画风设置 ---------------- */
async function loadStyle() {
  try {
    const r = await api('/api/style');
    const box = $('#stylePresets');
    const cur = (r.current || '').trim();

    const items = Object.entries(r.presets || {});
    box.innerHTML = items.map(function (kv) {
      const name = kv[0], text = kv[1];
      const on = (text.trim() === cur) ? ' on' : '';
      return '<button class="btn ghost style-chip' + on + '"'
        + ' data-preset="' + name + '"'
        + ' title="' + text + '"'
        + ' style="padding:6px 14px;border-radius:999px;">'
        + name + '</button>';
    }).join('');

    box.querySelectorAll('.style-chip').forEach(function (b) {
      b.onclick = async function () {
        try {
          await api('/api/style', {
            method: 'POST',
            body: JSON.stringify({preset: b.dataset.preset})
          });
          toast('画风切到：' + b.dataset.preset);
          loadStyle();
        } catch (e) { toast('切换失败：' + e.message); }
      };
    });

    $('#styleSuffix').value = cur;
    $('#styleCurrent').textContent = cur
      ? ('当前：' + cur)
      : '当前：不加水墨，用模型默认画风';
  } catch (e) {
    $('#styleCurrent').textContent = '读取失败：' + e.message;
  }
}

$('#btnStyleSave').onclick = async function () {
  try {
    await api('/api/style', {
      method: 'POST',
      body: JSON.stringify({suffix: $('#styleSuffix').value})
    });
    toast('画风已保存');
    loadStyle();
  } catch (e) { toast('保存失败：' + e.message); }
};

$('#btnStyleClear').onclick = async function () {
  if (!confirm('清空画风？之后出图会用模型默认画风（不带水墨）。')) return;
  try {
    await api('/api/style', {
      method: 'POST',
      body: JSON.stringify({suffix: ''})
    });
    toast('已清空画风');
    loadStyle();
  } catch (e) { toast('清空失败：' + e.message); }
};

'''

html = html.replace(anchor, CODE + anchor, 1)

# 在 loadSettings 里调用 loadStyle
old_call = "  if (v === 'settings') loadSettings();"
new_call = ("  if (v === 'settings') { loadSettings(); loadStyle(); }")
if old_call in html:
    html = html.replace(old_call, new_call, 1)
    print("✅ 已在 show() 里挂上 loadStyle()")
else:
    print("⚠️ 没找到 show() 里的 settings 分支")

io.open(P, 'w', encoding='utf-8').write(html)
print("✅ 已插入画风 JS")
print("文件: %.0f KB" % (len(html) / 1024))
