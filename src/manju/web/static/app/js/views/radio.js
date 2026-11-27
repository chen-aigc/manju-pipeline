/**
 * 电台页：TTS 口播 + BGM 垫底 + 字幕，产出一期音频节目。
 *
 * 这是管线的「副产物」——同一套 TTS/BGM 插件，换个编排方式
 * 就能出电台。页面把 schema 摊开，让人知道能填什么，
 * 再给一个 JSON 输入框让人直接写脚本。
 *
 * 为什么用 JSON 输入而不是可视化编排：
 *   segment 只有四种（口播/垫乐/音效/静默），编排逻辑是顺序列表，
 *   可视化拖拽的复杂度远高于收益。直接写 JSON 更快，也便于复制粘贴复用。
 */
import { Radio } from '../api.js';
import { el, mount, toast } from '../utils.js';

// 渲染 电台页：TTS 口播 + BGM 垫底 + 字幕，产出一期音频节目
export async function render(view) {
  const state = {
    schema: null,
    providers: [],
    busy: false,
  };

  const head = el('div', { class: 'panel' });
  const schemaBox = el('div', { class: 'panel' });
  const formBox = el('div', { class: 'panel' });
  mount(view, [head, schemaBox, formBox]);

  await load();

  async function load() {
    const [sc, pv] = await Promise.allSettled([
      Radio.schema(), Radio.providers(),
    ]);
    state.schema = sc.status === 'fulfilled' ? sc.value : null;
    state.providers = (pv.status === 'fulfilled' && pv.value
      && pv.value.providers) || [];
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderSchema();
    renderForm();
  }

  function renderHead() {
    const avail = state.providers.filter((p) => p.available);

    mount(head, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '电台'),
        el('span', {
          style: { fontSize: '12px',
                   color: avail.length ? 'var(--accent)' : 'var(--err)' },
        }, avail.length
          ? ('可用渲染器：' + avail.map((p) => p.name).join('、'))
          : '没有可用的渲染器'),
      ]),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '电台 = TTS 口播 + BGM 垫底 + 字幕，复用现有的语音和配乐插件，'
        + '不需要额外模型。'),
    ]);
  }

  function renderSchema() {
    const s = state.schema;
    if (!s) {
      mount(schemaBox, [el('p', { class: 'muted' }, '取不到 schema')]);
      return;
    }

    const fields = s.fields || {};
    const kinds = s.segment_kinds || {};
    const voices = s.voice_options || [];

    const fieldRows = Object.entries(fields).map(([k, v]) => ({
      k, v: String(v),
    }));
    const kindRows = Object.entries(kinds).map(([k, v]) => ({
      k: kindText(k), v: String(v),
    }));

    mount(schemaBox, [
      el('h2', {}, '能填什么'),
      el('div', { class: 'flex2' }, [
        el('div', { class: 'col' }, [
          el('h3', { style: { fontSize: '13px', marginBottom: '8px' } },
            '节目字段'),
          el('table', { class: 'tbl' }, [
            el('thead', {}, [el('tr', {}, [
              el('th', {}, '字段'), el('th', {}, '说明'),
            ])]),
            el('tbody', {}, fieldRows.map((r) => el('tr', {}, [
              el('td', { style: { fontWeight: '600' } }, r.k),
              el('td', { style: { fontSize: '12px' } }, r.v),
            ]))),
          ]),
        ]),
        el('div', { class: 'col' }, [
          el('h3', { style: { fontSize: '13px', marginBottom: '8px' } },
            '段落类型'),
          el('table', { class: 'tbl' }, [
            el('thead', {}, [el('tr', {}, [
              el('th', {}, '类型'), el('th', {}, '填什么'),
            ])]),
            el('tbody', {}, kindRows.map((r) => el('tr', {}, [
              el('td', { style: { fontWeight: '600' } }, r.k),
              el('td', { style: { fontSize: '12px' } }, r.v),
            ]))),
          ]),
        ]),
      ]),
      voices.length
        ? el('details', { style: { marginTop: '12px' } }, [
          el('summary', {
            class: 'muted',
            style: { cursor: 'pointer', fontSize: '13px' },
          }, '可用音色（' + voices.length + '）'),
          el('div', {
            style: { marginTop: '8px', display: 'flex',
                     flexWrap: 'wrap', gap: '6px' },
          }, voices.map((v) => el('span', {
            style: {
              padding: '2px 8px', borderRadius: '999px', fontSize: '11px',
              border: '1px solid var(--line)', color: 'var(--dim)',
            },
          }, v.desc + '（' + v.id + '）'))),
        ])
        : null,
    ]);
  }

  function renderForm() {
    const s = state.schema || {};
    const voices = s.voice_options || [];

    const titleIn = el('input', { type: 'text', style: { width: '100%' } });
    titleIn.value = '';
    titleIn.placeholder = '节目标题';

    const hostIn = el('input', { type: 'text', style: { width: '100%' } });
    hostIn.value = '';
    hostIn.placeholder = '主播名';

    const voiceSel = el('select', { style: { width: '100%' } },
      [el('option', { value: '' }, '（默认）')].concat(
        voices.map((v) => el('option', { value: v.id },
          v.desc + '（' + v.id + '）'))));

    // 预填一个最小可跑的脚本，省得用户对着空框发呆
    const ta = el('textarea', {
      rows: '10',
      spellcheck: 'false',
      style: { width: '100%', resize: 'vertical', padding: '10px',
               fontFamily: 'Consolas, monospace', fontSize: '12px',
               lineHeight: '1.7', borderRadius: '8px',
               border: '1px solid var(--line)',
               background: 'var(--panel2)', color: 'var(--text)' },
    });
    ta.value = JSON.stringify({
      segments: [
        { kind: 'speech', text: '欢迎收听本期节目。' },
        { kind: 'silence', duration: 0.6 },
        { kind: 'speech', text: '我们聊聊最近做的那套内容管线。' },
      ],
    }, null, 2);

    const btn = el('button', { class: 'ghost' }, '校验（不渲染）');
    const out = el('pre', {
      style: { marginTop: '12px', padding: '10px', borderRadius: '6px',
               background: 'var(--panel2)', fontSize: '12px',
               whiteSpace: 'pre-wrap', maxHeight: '260px',
               overflow: 'auto', display: 'none' },
    });

    btn.addEventListener('click', async () => {
      if (state.busy) return;
      let script;
      try {
        script = JSON.parse(ta.value || '{}');
      } catch (e) {
        toast('JSON 格式错误：' + e.message);
        return;
      }
      if (titleIn.value.trim()) script.title = titleIn.value.trim();
      if (hostIn.value.trim()) script.host = hostIn.value.trim();
      if (voiceSel.value) script.voice = voiceSel.value;

      state.busy = true;
      btn.textContent = '校验中…';
      try {
        const r = await Radio.render({ script, dry_run: true });
        out.style.display = '';
        out.textContent = JSON.stringify(r, null, 2);
      } catch (e) {
        out.style.display = '';
        out.textContent = '失败：' + e.message;
      } finally {
        state.busy = false;
        btn.textContent = '校验（不渲染）';
      }
    });

    mount(formBox, [
      el('h2', {}, '写一期节目'),
      el('div', { class: 'flex2' }, [
        el('div', { class: 'col' }, [
          el('label', {}, '标题'), titleIn,
          el('label', { style: { marginTop: '10px' } }, '主播'), hostIn,
          el('label', { style: { marginTop: '10px' } }, '音色'), voiceSel,
        ]),
        el('div', { class: 'col' }, [
          el('label', {}, '段落（JSON）'), ta,
        ]),
      ]),
      el('div', { style: { marginTop: '12px', display: 'flex',
                           gap: '10px', alignItems: 'center' } }, [
        btn,
        el('span', { class: 'muted', style: { fontSize: '12px' } },
          '校验通过后再调 /api/radio/render 真正渲染'),
      ]),
      out,
    ]);
  }
}

function kindText(k) {
  const m = {
    speech: '口播', music: '垫乐', sfx: '音效', silence: '静默',
  };
  return m[k] || k;
}
