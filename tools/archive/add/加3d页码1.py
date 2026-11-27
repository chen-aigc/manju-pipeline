# -*- coding: utf-8 -*-
"""给 Web 加 3D 场景页和电台页。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

HTML = r'D:\deepseek文件区\manju\src\manju\web\static\index.html'
c = io.open(HTML, encoding='utf-8').read()
orig = len(c)
changes = []

# ============ 1. 导航加两个按钮 ============
OLD_NAV = '''      <button data-view="assets">素材</button>'''
NEW_NAV = '''      <button data-view="ext3d">3D 场景</button>
      <button data-view="radio">电台</button>
      <button data-view="assets">素材</button>'''

if OLD_NAV in c:
    c = c.replace(OLD_NAV, NEW_NAV, 1)
    changes.append("导航加 3D / 电台")

# ============ 2. 加两个页面 section ============
SETTINGS_START = c.index('<section id="view-settings"')

SECTIONS = '''  <!-- ============ 3D 场景 ============ -->
  <section id="view-ext3d" class="hide">
    <div class="panel">
      <h2>3D 场景渲染</h2>
      <div class="row">
        <div style="flex:0 0 220px">
          <label>渲染器</label>
          <select id="d3Renderer"></select>
        </div>
        <div style="flex:0 0 260px">
          <label>场景</label>
          <select id="d3Scene"></select>
        </div>
        <div style="display:flex;align-items:flex-end;gap:8px">
          <button class="ghost" id="btnD3Reload">刷新</button>
        </div>
      </div>
      <p class="muted" id="d3Meta">加载中...</p>
    </div>

    <div class="panel">
      <h3>渲染参数</h3>
      <div class="row">
        <div style="flex:0 0 110px">
          <label>宽</label>
          <input id="d3W" type="number" value="1080" min="64" max="3840">
        </div>
        <div style="flex:0 0 110px">
          <label>高</label>
          <input id="d3H" type="number" value="1920" min="64" max="3840">
        </div>
        <div style="flex:0 0 90px">
          <label>FPS</label>
          <input id="d3Fps" type="number" value="24" min="1" max="60">
        </div>
        <div style="flex:0 0 110px">
          <label>时长(秒)</label>
          <input id="d3Dur" type="number" value="3" min="0.2" max="60" step="0.5">
        </div>
        <div style="flex:0 0 110px">
          <label>采样</label>
          <input id="d3Samples" type="number" value="16" min="1" max="512">
        </div>
        <div style="flex:0 0 170px">
          <label>引擎</label>
          <select id="d3Engine">
            <option value="BLENDER_EEVEE">EEVEE（快）</option>
            <option value="CYCLES">Cycles（真实）</option>
            <option value="BLENDER_WORKBENCH">Workbench（纯色）</option>
          </select>
        </div>
        <div style="flex:0 0 130px">
          <label>透明背景</label>
          <select id="d3Alpha">
            <option value="1">是（RGBA）</option>
            <option value="0">否</option>
          </select>
        </div>
      </div>

      <h4 style="margin-top:14px">相机轨迹</h4>
      <div class="muted" style="font-size:11px;margin-bottom:8px">
        留空则用静止相机。每行一个关键帧：帧号, x, y, z, 俯仰, 偏航, 焦距
      </div>
      <textarea id="d3Keys" rows="4" style="font-family:monospace;font-size:12px"
        placeholder="0, 5, -5, 3, 60, 45, 50
30, 4, -6, 3, 60, 30, 50"></textarea>

      <div style="margin-top:14px;display:flex;gap:10px;align-items:center">
        <button class="primary" id="btnD3Render">开始渲染</button>
        <button class="ghost" id="btnD3Preview">预检</button>
        <span class="muted" id="d3Hint"></span>
      </div>
    </div>

    <div class="panel" id="d3ResultPanel" style="display:none">
      <h3>渲染结果</h3>
      <div id="d3Result"></div>
      <div id="d3Frames" style="display:flex;gap:6px;flex-wrap:wrap;margin-top:12px"></div>
    </div>
  </section>

  <!-- ============ 电台 ============ -->
  <section id="view-radio" class="hide">
    <div class="panel">
      <h2>电台节目</h2>
      <div class="row">
        <div style="flex:0 0 200px">
          <label>渲染器</label>
          <select id="rdProvider"></select>
        </div>
        <div style="flex:1">
          <label>节目标题</label>
          <input id="rdTitle" placeholder="例如：深夜茶馆 第 1 期">
        </div>
        <div style="flex:0 0 180px">
          <label>主播音色</label>
          <select id="rdVoice">
            <option value="zh-CN-XiaoxiaoNeural">晓晓（女声）</option>
            <option value="zh-CN-YunxiNeural">云希（男声）</option>
            <option value="zh-CN-YunyangNeural">云扬（男声·新闻）</option>
            <option value="zh-CN-XiaoyiNeural">晓伊（女声·活泼）</option>
            <option value="zh-CN-YunjianNeural">云健（男声·解说）</option>
          </select>
        </div>
      </div>
      <label style="margin-top:8px">BGM 文件路径（可选）</label>
      <input id="rdBgm" placeholder="D:\...\music.mp3">
      <div class="row" style="margin-top:8px">
        <div style="flex:0 0 160px">
          <label>BGM 音量</label>
          <input id="rdBgmVol" type="number" value="0.25" min="0" max="1" step="0.05">
        </div>
      </div>
    </div>

    <div class="panel">
      <div style="display:flex;align-items:center;justify-content:space-between">
        <h3 style="margin:0">节目段落</h3>
        <div style="display:flex;gap:8px">
          <button class="ghost" id="btnRdAddSpeech">+ 口播</button>
          <button class="ghost" id="btnRdAddSilence">+ 静音</button>
        </div>
      </div>
      <div id="rdSegments" style="margin-top:12px"></div>
      <p class="muted" id="rdEstimate" style="margin-top:10px"></p>
    </div>

    <div class="panel">
      <div style="display:flex;gap:10px;align-items:center">
        <button class="primary" id="btnRdRender">生成电台</button>
        <button class="ghost" id="btnRdPreview">预检</button>
        <span class="muted" id="rdHint"></span>
      </div>
    </div>

    <div class="panel" id="rdResultPanel" style="display:none">
      <h3>输出</h3>
      <div id="rdResult"></div>
      <div id="rdSubtitle" style="margin-top:12px;font-size:12px;
           background:#f8f9fa;padding:12px;border-radius:6px;
           white-space:pre-wrap;max-height:300px;overflow:auto"></div>
    </div>
  </section>

'''

c = c[:SETTINGS_START] + SECTIONS + c[SETTINGS_START:]
changes.append("加 3D + 电台页面")

# ============ 3. 改 show() 的页面列表和分支 ============
OLD_LIST = """  ['home','job','chapter','memory','logs','monitor','story','audit','assets','versions','snapshots','resources','trash','users','settings'].forEach(k => {"""
NEW_LIST = """  ['home','job','chapter','memory','logs','monitor','story','audit','ext3d','radio','assets','versions','snapshots','resources','trash','users','settings'].forEach(k => {"""

if OLD_LIST in c:
    c = c.replace(OLD_LIST, NEW_LIST, 1)
    changes.append("show() 加页面名")
else:
    print("⚠️ 没找到页面列表")

OLD_SHOW = """  if (v === 'assets') initAssets();"""
NEW_SHOW = """  if (v === 'ext3d') initExt3D();
  if (v === 'radio') initRadio();
  if (v === 'assets') initAssets();"""

if OLD_SHOW in c:
    c = c.replace(OLD_SHOW, NEW_SHOW, 1)
    changes.append("show() 加分支")
else:
    print("⚠️ 没找到 assets 分支")

io.open(HTML, 'w', encoding='utf-8').write(c)
print("HTML: %d -> %d (%+d)" % (orig, len(c), len(c) - orig))
print()
for ch in changes:
    print("  ✅", ch)
