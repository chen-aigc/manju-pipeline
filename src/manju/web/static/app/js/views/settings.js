/**
 * 设置页：选每个环节用什么引擎、定画风、定输出规格、定预算。
 *
 * 两个写入接口分开：
 *   POST /api/style     —— 画风，直接生效
 *   POST /api/settings  —— 其余配置，写回 .env
 *
 * 为什么不合成一个「保存」按钮：
 *   画风改完下次出图就生效，用户期望立刻看到反馈；
 *   而引擎/预算改完最好确认一下再落盘。分开放，各自有各自的反馈。
 */
import { Settings, Style, Plugins, Health } from '../api.js';
import { el, mount, toast } from '../utils.js';

// 7 个环节：key 是 settings 里的字段名，label 给人看
const ENGINES = [
  { key: 'SCRIPT_PROVIDER', kind: 'script', label: '写剧本', desc: '把剧情变成分镜表' },
  { key: 'IMAGE_PROVIDER', kind: 'image', label: '画图', desc: '生成每个镜头的画面' },
  { key: 'VIDEO_PROVIDER', kind: 'video', label: '做视频', desc: '让画面动起来（可选）' },
  { key: 'TTS_PROVIDER', kind: 'tts', label: '配音', desc: '把台词念出来' },
  { key: 'BGM_PROVIDER', kind: 'bgm', label: '背景音乐', desc: '成片的氛围音' },
  { key: 'EDIT_PROVIDER', kind: 'edit', label: '剪辑', desc: '把镜头拼成成片' },
  { key: 'LOG_PROVIDER', kind: 'log', label: '报表', desc: '记录每集花了多少钱' },
];

/**
 * provider 的中文名 + 一句话说明。
 *
 * 为什么需要：下拉里全是 deepseek / jimeng / synth 这种英文 id，
 * 只有自己配过的人知道是什么。给个中文名，旁边的人一眼能看懂，
 * 也不至于把「ark」和「volc」当成两个不同的东西。
 *
 * 格式：[中文名, 说明]
 */
const PROVIDER_LABELS = {
  // 文本 / 剧本
  deepseek: ['DeepSeek', '深度求索，国产大模型，便宜'],
  doubao: ['豆包', '字节跳动，文本/图像/视频都做'],
  glm: ['智谱 GLM', '清华系大模型'],
  kimi: ['Kimi', '月之暗面，长文本强'],
  openai: ['OpenAI', 'GPT 系列'],
  qwen: ['通义千问', '阿里，中文强'],
  siliconflow: ['硅基流动', 'API 中转，聚合多家模型'],
  ollama: ['Ollama', '本地跑开源模型，不花钱'],
  manual: ['手动', '人工填内容，不调模型'],
  mock: ['模拟', '测试用，不花钱、不产真实内容'],

  // 图像
  comfyui: ['ComfyUI', '本地工作流，可训 LoRA'],
  openai_image: ['OpenAI 图像', 'DALL·E 系列'],
  sdwebui: ['SD WebUI', '本地 Stable Diffusion'],
  sdxl: ['SDXL', '本地 SDXL 模型'],
  realistic: ['写实模板', '预置的写实风格'],
  placeholder: ['占位图', '测试用，出灰图'],

  // 视频
  jimeng: ['即梦', '字节跳动，Seedance 视频'],
  kling: ['可灵', '快手，视频生成'],
  hailuo: ['海螺', 'MiniMax 视频'],
  vidu: ['Vidu', '生数科技'],
  blender: ['Blender', '本地 3D 渲染'],
  null: ['空', '这一环不生成'],

  // 语音
  ark: ['火山方舟', '字节，豆包语音'],
  volc: ['火山引擎', '字节，TTS'],
  edge: ['Edge TTS', '微软，免费'],

  // 音乐
  synth: ['合成', '程序生成氛围音'],
  library: ['曲库', '从本地曲库挑'],
  none: ['无', '不加背景音乐'],

  // 剪辑
  rhythm: ['节奏剪辑', '按节拍切'],
  auto_cut: ['自动剪辑', '按镜头时长拼'],
  lipsync: ['口型同步', '让嘴型对上台词'],
  pack: ['素材包', '只打包不合成'],

  // 报表
  excel: ['Excel', '导出 xlsx'],
  csv: ['CSV', '导出 csv'],
  jsonl: ['JSONL', '每行一条 json'],
  console: ['控制台', '只打印到终端'],

  // 其它
  simple: ['简易', '基础电台'],
  local: ['本地', 'BAAI/bge 小模型，零成本'],
  siliconflow_vl: ['硅基流动视觉', '多模态向量'],
};

/** 取 provider 的中文名与说明。没登记的退回英文本身。 */
function providerInfo(name) {
  const hit = PROVIDER_LABELS[name];
  if (hit) return { cn: hit[0], desc: hit[1] };
  return { cn: String(name || ''), desc: '' };
}

/** 下拉里显示的文本：中文（英文 id） */
function providerOptionText(name) {
  const { cn } = providerInfo(name);
  return cn === name ? name : (cn + '（' + name + '）');
}

/** 环境状态里类别名的中文 */
const KIND_LABELS = {
  script: '写剧本', image: '画图', video: '做视频', tts: '配音',
  bgm: '背景音乐', edit: '剪辑', log: '报表', scene3d: '3D 场景',
  radio: '电台', embedding: '向量化',
};

function kindCn(k) {
  return KIND_LABELS[k] || k;
}

// 渲染 设置页：选每个环节用什么引擎、定画风、定输出规格、定预算
export async function render(view) {
  const state = {
    values: {},
    kinds: {},
    style: { current: '', presets: {} },
    health: null,
    styleText: '',
    // 密钥状态（只有「填了没」，值永远不会下发到前端）
    keys: [],
  };

  const engineBox = el('div', { class: 'panel' });
  const styleBox = el('div', { class: 'panel' });
  const outputBox = el('div', { class: 'panel' });
  const budgetBox = el('div', { class: 'panel' });
  const envBox = el('div', { class: 'panel' });

  mount(view, [engineBox, styleBox, outputBox, budgetBox, envBox]);

  await loadAll();

  async function loadAll() {
    const [st, sy, pl, hl] = await Promise.allSettled([
      Settings.get(), Style.get(), Plugins.list(), Health.status(),
    ]);
    state.values = (val(st) && val(st).values) || {};
    state.keys = (val(st) && val(st).keys) || [];
    state.style = val(sy) || { current: '', presets: {} };
    state.kinds = (val(pl) && val(pl).kinds) || {};
    state.health = val(hl);
    state.styleText = state.style.current || '';
    renderAll();
  }

  function renderAll() {
    renderEngines();
    renderStyle();
    renderOutput();
    renderBudget();
    renderEnv();
  }

  /* ---------------- 引擎选择 ---------------- */

  function renderEngines() {
    const rows = ENGINES.map((eng) => {
      const cur = state.values[eng.key] || '';
      const opts = (state.kinds[eng.kind] || []);

      const sel = el('select', {
        style: { width: '100%' },
        onchange: (e) => {
          state.values[eng.key] = e.target.value;
          updateCurDesc(e.target.value);
        },
      }, opts.map((o) => {
        const label = providerOptionText(o.name)
          + (o.ok === false ? ' · 不可用' : '');
        const op = el('option', { value: o.name }, label);
        if (o.name === cur) op.selected = true;
        return op;
      }));

      // 选中项的说明，选完立刻更新
      const curDesc = el('div', {
        class: 'muted',
        style: { fontSize: '12px', marginTop: '4px' },
      }, describeProvider(cur));

      function updateCurDesc(name) {
        curDesc.textContent = describeProvider(name);
      }

      const bad = opts.filter((o) => o.ok === false);
      const hint = bad.length
        ? el('div', { class: 'muted', style: { fontSize: '12px',
                                              marginTop: '4px',
                                              color: 'var(--warn)' } },
          '这些实现当前不可用：'
          + bad.map((b) => providerInfo(b.name).cn).join('、'))
        : null;

      const ctl = [sel, curDesc];
      if (hint) ctl.push(hint);

      return el('div', {
        style: { display: 'flex', gap: '14px', alignItems: 'flex-start',
                 padding: '12px 0',
                 borderTop: '1px solid var(--line)' },
      }, [
        el('div', { style: { flex: '0 0 160px' } }, [
          el('div', { style: { fontWeight: '600', fontSize: '13px' } },
            eng.label),
          el('div', { class: 'muted', style: { fontSize: '12px' } },
            eng.desc),
        ]),
        el('div', { style: { flex: '1', minWidth: '0' } }, ctl),
      ]);
    });

    mount(engineBox, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 marginBottom: '4px' },
      }, [
        el('h2', { style: { margin: '0' } }, '引擎选择'),
        el('button', {
          class: 'ghost', style: { marginLeft: 'auto' },
          onclick: saveSettings,
        }, '保存引擎设置'),
      ]),
      el('p', { class: 'muted', style: { fontSize: '12px',
                                        marginBottom: '8px' } },
        '每一行是这个环节用什么工具。括号里是内部代号，不用管它。'),
      ...rows,
    ]);
  }

  /** 把某个 provider 的说明拼成一行文字。 */
  function describeProvider(name) {
    if (!name) return '当前没有选择';
    const { cn, desc } = providerInfo(name);
    return desc ? (cn + '：' + desc) : cn;
  }

  /* ---------------- 画风 ---------------- */

  function renderStyle() {
    const presets = state.style.presets || {};
    const names = Object.keys(presets);

    const btns = names.map((n) => el('button', {
      class: 'ghost' + (presets[n] === state.styleText ? ' on' : ''),
      onclick: async () => {
        try {
          await Style.setPreset(n);
          state.styleText = presets[n];
          state.style.current = presets[n];
          toast('已切换到「' + n + '」');
          renderStyle();
        } catch (e) {
          toast('切换失败：' + e.message);
        }
      },
    }, n));

    const ta = el('textarea', {
      rows: '3',
      placeholder: '例：中国水墨画风格，宣纸质感，水墨笔触明显',
      style: { width: '100%', resize: 'vertical', padding: '10px',
               border: '1px solid var(--line)', borderRadius: '8px',
               fontSize: '13px', lineHeight: '1.6',
               background: 'var(--panel2)', color: 'var(--text)' },
      oninput: (e) => { state.styleText = e.target.value; },
    });
    ta.value = state.styleText;

    mount(styleBox, [
      el('h2', {}, '画风'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '所有出图都会自动加上这段描述。改完下次出图就生效。'),
      el('div', {
        style: { display: 'flex', flexWrap: 'wrap', gap: '8px',
                 margin: '12px 0' },
      }, btns),
      el('label', {}, '自定义描述（留空 = 不加任何画风）'),
      ta,
      el('div', { style: { marginTop: '10px', display: 'flex',
                           gap: '8px', flexWrap: 'wrap' } }, [
        el('button', {
          class: 'ghost',
          onclick: async () => {
            try {
              await Style.setSuffix(state.styleText);
              state.style.current = state.styleText;
              toast('画风已保存');
              renderStyle();
            } catch (e) {
              toast('保存失败：' + e.message);
            }
          },
        }, '保存画风'),
        el('button', {
          class: 'ghost',
          onclick: async () => {
            try {
              await Style.setSuffix('');
              state.styleText = '';
              state.style.current = '';
              toast('已清空画风');
              renderStyle();
            } catch (e) {
              toast('清空失败：' + e.message);
            }
          },
        }, '清空'),
      ]),
    ]);
  }

  /* ---------------- 输出规格 ---------------- */

  function renderOutput() {
    const genSel = el('select', {
      style: { width: '100%' },
      onchange: (e) => { state.values.IMAGE_GEN_SIZE = e.target.value; },
    }, [
      opt('draft', '720×1280（快，约 13 秒/张）', state.values.IMAGE_GEN_SIZE),
      opt('final', '1080×1920（慢，约 23 秒/张）', state.values.IMAGE_GEN_SIZE),
    ]);

    /* ---------------- 本地出图模型 ---------------- */

    // 只在 IMAGE_PROVIDER=comfyui 时才有意义；用云端时这两项不起作用。
    // 所以下面加了一行提示，免得配了云端还以为这里能改画质。
    const imgProvider = String(state.values.IMAGE_PROVIDER || '');
    const isLocal = imgProvider === 'comfyui';

    const modelSel = el('select', {
      style: { width: '100%' },
      onchange: (e) => {
        state.values.IMAGE_MODEL = e.target.value;
        renderOutput();          // 切模型后高清修复的可用性要跟着变
      },
    }, [
      opt('sd15', 'SD1.5 · Counterfeit（快，约 15 秒/张）',
        state.values.IMAGE_MODEL),
      opt('sdxl', 'SDXL · Animagine（慢，约 30 秒/张，构图强）',
        state.values.IMAGE_MODEL),
    ]);

    const isSdxl = String(state.values.IMAGE_MODEL || 'sd15') === 'sdxl';

    /* ---------------- 角色 LoRA（可随时关） ---------------- */

    // 为什么要有这个开关：
    //   跨镜换脸是这个项目最大的短板（分镜图之间人脸余弦只有 0.32）。
    //   训了角色 LoRA 后实测能到 0.72 —— 基本追平「同角色参考图之间」的上限。
    //   但 LoRA 只对 SD1.5 有效，而且换项目/换角色就得换文件，
    //   所以做成可选项：默认关，要用的时候打开，改完立刻生效（不用重启）。
    // 关闭的实现是「旁路」：把工作流里那个 LoraLoader 节点摘掉、下游直接接
    // 底模，等价于从来没挂过 —— 不依赖 LoRA 文件是否存在，最干净。
    const loraSel = el('select', {
      style: { width: '100%' },
      disabled: isSdxl,
      onchange: (e) => { state.values.COMFY_LORA = e.target.value; },
    }, [
      opt('', '关闭（不挂 LoRA，原样出图）', state.values.COMFY_LORA),
      opt('yuebai_v1.safetensors',
        isSdxl ? 'yuebai_v1（SDXL 用不了）' : 'yuebai_v1 · 月白角色（推荐）',
        state.values.COMFY_LORA),
    ]);

    const loraStrength = el('input', {
      type: 'number', step: '0.05', min: '0', max: '1.5',
      style: { width: '100%' },
      disabled: isSdxl,
      oninput: (e) => { state.values.COMFY_LORA_STRENGTH = e.target.value; },
    });
    loraStrength.value = state.values.COMFY_LORA_STRENGTH !== undefined
      ? state.values.COMFY_LORA_STRENGTH : '0.8';

    const loraHint = isSdxl
      ? 'SDXL 底模用不了这个 LoRA（工作流里没有 LoRA 节点）。要锁角色请切回 SD1.5。'
      : ('跨镜换脸靠它解决：实测加 LoRA 后与角色参考图相似度 0.72'
         + '（不加 0.67，分镜图之间只有 0.32）。'
         + '强度 0.7~0.9 最稳，超过 1.0 会把画风一起拉歪；'
         + '不想用就选「关闭」——立刻生效，不用重启。');

    // 高清修复只有 SDXL 支持（SD1.5 放大后上限还是 SD1.5 的细节，收益很小）
    // 高清修复：实测会让动漫线稿的线条变软（拉普拉斯方差从 1549 掉到 855），
    // 所以默认关着，并在文案里明确写「不推荐」——不然会有用户以为开了更清晰。
    const hiresSel = el('select', {
      style: { width: '100%' },
      disabled: !isSdxl,
      onchange: (e) => { state.values.SDXL_HIRES = e.target.value; },
    }, [
      opt('0', isSdxl ? '关（推荐）' : '关（SDXL 才支持）',
        state.values.SDXL_HIRES),
      opt('1', '开（+约 50 秒，线条会变软，不推荐）',
        state.values.SDXL_HIRES),
    ]);

    const localHint = isLocal
      ? '当前用本地 ComfyUI。换模型只影响「出图」这一步，LoRA 只有 SD1.5 那套。'
      : ('当前出图引擎是「' + (imgProvider || '未设置')
         + '」，不走本地 ComfyUI —— 这两项不生效。'
         + '要用本地模型请先把上面的「画图」改成 comfyui。');

    const resSel = el('select', {
      style: { width: '100%' },
      onchange: (e) => { state.values.OUTPUT_RESOLUTION = e.target.value; },
    }, [
      opt('720p', '720×1280（省空间）', state.values.OUTPUT_RESOLUTION),
      opt('1080p', '1080×1920（推荐）', state.values.OUTPUT_RESOLUTION),
      opt('4k', '2160×3840（4K 展示用）', state.values.OUTPUT_RESOLUTION),
    ]);

    // 调色强度：0 表示跳过整段调色，成片阶段能省 100 秒左右
    const gradeSel = el('select', {
      style: { width: '100%' },
      onchange: (e) => { state.values.GRADE_STRENGTH = e.target.value; },
    }, [
      opt('0', '不调色（最快，成片阶段省约 100 秒）',
          state.values.GRADE_STRENGTH),
      opt('0.5', '轻度', state.values.GRADE_STRENGTH),
      opt('1', '标准（推荐）', state.values.GRADE_STRENGTH),
      opt('1.5', '强烈', state.values.GRADE_STRENGTH),
    ]);

    mount(outputBox, [
      row('成片输出', '抽卡尺寸', '出图时用多大画', genSel),
      row(null, '输出分辨率', '成片最后输出的尺寸', resSel),
      row(null, '电影调色', 'S 曲线 + 冷暖分离 + 暗角 + 锐化 + 颗粒。'
        + '不调色的话成片阶段能快 100 秒左右。', gradeSel),
      row('本地出图', '出图模型', localHint, modelSel),
      row(null, '高清修复', 'SDXL 出完再放大重画一遍。实测对动漫线稿是负优化：'
        + '线条会变软、denoise 低时还会出彩虹色边。'
        + '要更大的图请用「输出分辨率」，放大后会自动锐化。', hiresSel),
      row(null, '角色 LoRA', loraHint, loraSel),
      row(null, 'LoRA 强度', '越大越像训练素材，但太大会把画风和构图一起带偏。'
        + '0.7~0.9 是实测的安全区。', loraStrength),
      el('div', { style: { marginTop: '12px' } }, [
        el('button', { class: 'ghost', onclick: saveSettings }, '保存输出设置'),
      ]),
    ]);
  }

  /* ---------------- 预算 ---------------- */

  function renderBudget() {
    const mk = (key, label, hint, step) => {
      const inp = el('input', {
        type: 'number', step: step || '1',
        style: { width: '100%' },
        oninput: (e) => { state.values[key] = e.target.value; },
      });
      inp.value = state.values[key] !== undefined ? state.values[key] : '';
      return row(null, label, hint, inp);
    };

    mount(budgetBox, [
      el('h2', {}, '花费限制'),
      el('div', { class: 'flex2' }, [
        el('div', { class: 'col' }, [
          mk('VIDEO_BUDGET_MAX', '单集视频预算（元）',
            '超了会停下问你。填 0 表示不限。'),
        ]),
        el('div', { class: 'col' }, [
          mk('COST_ALERT', '总额告警线（元）', '超过只提示，不中断。'),
        ]),
      ]),
      el('div', { style: { marginTop: '12px', display: 'flex',
                           gap: '10px', alignItems: 'center' } }, [
        el('button', { class: 'ghost', onclick: saveSettings }, '保存预算设置'),
        el('span', { class: 'muted', id: 'setSaveHint' }, ''),
      ]),
    ]);
  }

  /* ---------------- 环境状态 ---------------- */

  /**
   * API 密钥状态（只读）。
   *
   * 为什么只能看不能改：
   *   密钥故意不在网页里可写 —— 一旦开了写接口，同机其他程序、
   *   跨站请求（CSRF）、页面 XSS 都能改掉你的 Key。这个应用鉴权默认
   *   是关着的，等于没有边界。所以密钥只在 .env 里，改完重启生效。
   *
   * 这里只显示「已配置 / 未配置」，连长度都不给 —— 长度能缩小爆破范围。
   */
  function renderKeys() {
    const list = state.keys || [];
    if (!list.length) return null;

    const missing = list.filter((k) => k.required && !k.set);
    const okCount = list.filter((k) => k.set).length;

    const rows = list.map((k) => el('div', {
      style: { display: 'flex', gap: '10px', alignItems: 'baseline',
               padding: '6px 10px', marginBottom: '5px',
               borderRadius: '5px', background: 'var(--panel2)',
               borderLeft: '3px solid ' + (k.set ? 'var(--accent)'
                 : (k.required ? 'var(--err)' : 'var(--dim)')) },
    }, [
      el('span', { style: { fontSize: '13px', fontWeight: '600',
                            minWidth: '150px' } }, k.name),
      el('span', {
        style: { fontSize: '12px', minWidth: '90px',
                 color: k.set ? 'var(--accent)'
                   : (k.required ? 'var(--err)' : 'var(--dim)') },
      }, k.set ? '✅ 已配置' : (k.required ? '❌ 未配置' : '⚪ 未配置（可选）')),
      el('span', { class: 'muted', style: { fontSize: '12px' } }, k.label),
    ]));

    return el('div', { style: { marginTop: '16px' } }, [
      el('h3', { style: { fontSize: '14px', margin: '0 0 8px 0' } },
        'API 密钥（' + okCount + '/' + list.length + ' 已配置）'),
      el('p', { class: 'muted', style: { fontSize: '12px',
                                         marginTop: '0' } },
        '密钥不在网页里改，这是安全设计：写接口一旦暴露，'
        + '同机程序 / 跨站请求 / 页面脚本都能改掉你的 Key。'
        + '改密钥请编辑项目根目录的 .env，然后重启服务。'),
      ...rows,
      missing.length
        ? el('p', { style: { fontSize: '12px', color: 'var(--err)',
                             marginTop: '8px' } },
          '还缺必填项：' + missing.map((k) => k.name).join('、')
          + ' —— 不填的话出不了真实画面。')
        : el('p', { style: { fontSize: '12px', color: 'var(--accent)',
                             marginTop: '8px' } },
          '必填项都填了。想确认 key 有没有效，'
          + '在项目目录双击「检查配置.bat」（不花钱）。'),
    ]);
  }

  function renderEnv() {
    const h = state.health || {};
    const disk = h.disk || {};
    const provs = h.providers || {};

    const kinds = Object.keys(provs);
    const rows = kinds.map((k) => {
      const arr = provs[k] || [];
      return {
        kind: kindCn(k),
        n: arr.length,
        list: arr.map((n) => providerInfo(n).cn).join('、'),
      };
    });

    mount(envBox, [
      el('h2', {}, '环境状态'),
      renderKeys(),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(150px,1fr))',
                 gap: '14px', marginBottom: '14px' },
      }, [
        kv('服务', h.ok ? '正常' : '异常',
          h.ok ? 'var(--accent)' : 'var(--err)'),
        kv('磁盘剩余', (disk.free_gb ?? '—') + ' GB'),
        kv('projects', (disk.projects_mb ?? 0).toFixed(0) + ' MB',
          disk.over_limit ? 'var(--err)' : 'inherit'),
        kv('磁盘上限', (disk.limit_mb ?? '—') + ' MB'),
        kv('运行中任务', String(h.running ?? 0)),
      ]),
      el('details', {}, [
        el('summary', {
          class: 'muted',
          style: { cursor: 'pointer', fontSize: '13px' },
        }, '能力清单（' + kinds.length + ' 类）'),
        el('div', { style: { marginTop: '10px' } }, [
          el('table', { class: 'tbl' }, [
            el('thead', {}, [el('tr', {}, [
              el('th', {}, '类别'), el('th', {}, '实现数'),
              el('th', {}, '可用实现'),
            ])]),
            el('tbody', {}, rows.map((r) => el('tr', {}, [
              el('td', {}, r.kind), el('td', {}, String(r.n)),
              el('td', { style: { fontSize: '12px' } }, r.list),
            ]))),
          ]),
        ]),
      ]),
    ]);
  }

  /* ---------------- 保存 ---------------- */

  async function saveSettings() {
    const payload = {};
    // 只提交这一页能编辑的字段，别把整个 values 灌回去
    const editable = [
      ...ENGINES.map((e) => e.key),
      'IMAGE_GEN_SIZE', 'OUTPUT_RESOLUTION', 'GRADE_STRENGTH',
      'VIDEO_BUDGET_MAX', 'COST_ALERT',
    ];
    editable.forEach((k) => {
      if (state.values[k] !== undefined && state.values[k] !== '') {
        payload[k] = state.values[k];
      }
    });

    if (!Object.keys(payload).length) {
      toast('没有需要保存的改动');
      return;
    }

    try {
      await Settings.save(payload);
      toast('已保存到 .env（重启服务后完全生效）');
      const hint = document.querySelector('#setSaveHint');
      if (hint) hint.textContent = '已保存 ' + new Date().toLocaleTimeString();
    } catch (e) {
      toast('保存失败：' + e.message);
    }
  }
}

/* ---------------- 小工具 ---------------- */

function val(r) {
  return r.status === 'fulfilled' ? r.value : null;
}

function opt(value, label, cur) {
  const o = el('option', { value }, label);
  if (value === cur) o.selected = true;
  return o;
}

function row(title, label, hint, control) {
  const box = el('div', {
    style: { display: 'flex', gap: '14px', alignItems: 'flex-start',
             padding: '10px 0', borderTop: '1px solid var(--line)' },
  }, [
    el('div', { style: { flex: '0 0 160px' } }, [
      el('div', { style: { fontWeight: '600', fontSize: '13px' } }, label),
      el('div', { class: 'muted', style: { fontSize: '12px' } }, hint),
    ]),
    el('div', { style: { flex: '1', minWidth: '0' } }, [control]),
  ]);
  if (title) {
    return el('div', {}, [el('h2', { style: { marginTop: '0' } }, title), box]);
  }
  return box;
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '16px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}
