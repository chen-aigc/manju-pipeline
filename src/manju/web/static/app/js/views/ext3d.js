/**
 * 3D 页：Blender 场景渲染。
 *
 * 这一页在当前环境下基本是「看一眼能不能用」——
 * 实测 blender.exe 路径是坏的，所以 available 一直是 false。
 * 但保留页面有价值：换台机器、装上 Blender 之后这里就是入口。
 */
import { ThreeD } from '../api.js';
import { el, mount, table, toast } from '../utils.js';

// 渲染 3D 页：Blender 场景渲染
export async function render(view) {
  const state = { data: null, busy: false };

  const head = el('div', { class: 'panel' });
  const sceneBox = el('div', { class: 'panel' });
  const renderBox = el('div', { class: 'panel' });
  mount(view, [head, sceneBox, renderBox]);

  await load();

  async function load() {
    try {
      state.data = await ThreeD.scenes();
    } catch (e) {
      state.data = null;
      toast('读取 3D 场景失败：' + e.message);
    }
    renderAll();
  }

  function renderAll() {
    renderHead();
    renderScenes();
    renderForm();
  }

  function renderHead() {
    const d = state.data || {};
    const ok = !!d.available;

    const children = [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '3D 场景'),
        tag(ok ? '可用' : '不可用',
          ok ? 'var(--accent)' : 'var(--err)'),
        el('button', {
          class: 'ghost', style: { marginLeft: 'auto' },
          onclick: () => load(),
        }, '刷新'),
      ]),
    ];

    if (!ok) {
      children.push(el('div', {
        style: { marginTop: '12px', padding: '12px',
                 background: 'rgba(220,38,38,.06)',
                 border: '1px solid var(--err)', borderRadius: '8px' },
      }, [
        el('p', { style: { color: 'var(--err)', fontWeight: '600' } },
          d.note || 'Blender 不可用'),
        el('p', { class: 'muted', style: { fontSize: '12px',
                                          marginTop: '6px' } },
          '配置的路径：' + (d.blender_exe || '—')),
        el('p', { class: 'muted', style: { fontSize: '12px' } },
          '装上 Blender 并把 BLENDER_EXE 指过去，这一页就能用。'),
      ]));
    }

    mount(head, children);
  }

  function renderScenes() {
    const d = state.data || {};
    const scenes = d.scenes || [];
    const renderers = d.renderers || [];

    const children = [
      el('h2', {}, '场景（' + scenes.length + '）'),
    ];

    if (!scenes.length) {
      children.push(el('p', { class: 'muted' }, '没有找到 .blend 场景'));
    } else {
      children.push(table([
        { key: 'name', label: '场景名' },
        { key: 'path', label: '路径', fmt: (v) => {
          const s = String(v || '');
          return s.length > 60 ? '…' + s.slice(-58) : s;
        } },
      ], scenes));
    }

    children.push(el('h2', { style: { marginTop: '18px' } },
      '渲染器（' + renderers.length + '）'));
    children.push(table([
      { key: 'name', label: '名称' },
      { key: 'available', label: '可用', fmt: (v) => (v ? '是' : '否') },
      { key: 'engines', label: '引擎',
        fmt: (v) => (v && v.length ? v.join('、') : '—') },
    ], renderers, '没有渲染器'));

    mount(sceneBox, children);
  }

  function renderForm() {
    const d = state.data || {};
    const firstScene = (d.scenes || [])[0];

    const nameIn = el('input', {
      type: 'text',
      style: { width: '100%' },
      placeholder: '场景名（scene_path 留空时用）',
    });
    nameIn.value = firstScene ? firstScene.name : '';

    const outIn = el('input', {
      type: 'text', style: { width: '100%' }, placeholder: '3d',
    });
    outIn.value = '3d';

    const btn = el('button', { class: 'ghost' }, '校验（不渲染）');
    const result = el('pre', {
      style: { marginTop: '12px', padding: '10px', borderRadius: '6px',
               background: 'var(--panel2)', fontSize: '12px',
               whiteSpace: 'pre-wrap', maxHeight: '240px',
               overflow: 'auto', display: 'none' },
    });

    btn.addEventListener('click', async () => {
      if (state.busy) return;
      state.busy = true;
      btn.textContent = '校验中…';
      try {
        const r = await ThreeD.render({
          scene_name: nameIn.value.trim() || 'scene',
          out_name: outIn.value.trim() || '3d',
          dry_run: true,
        });
        result.style.display = '';
        result.textContent = JSON.stringify(r, null, 2);
      } catch (e) {
        result.style.display = '';
        result.textContent = '失败：' + e.message;
      } finally {
        state.busy = false;
        btn.textContent = '校验（不渲染）';
      }
    });

    mount(renderBox, [
      el('h2', {}, '渲染'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '先「校验」确认参数和场景都对，再真正渲染。'
        + '渲染会调 Blender，比较慢，所以这里只放校验按钮。'),
      el('div', { class: 'flex2' }, [
        el('div', { class: 'col' }, [
          el('label', {}, '场景名'), nameIn,
        ]),
        el('div', { class: 'col' }, [
          el('label', {}, '输出目录'), outIn,
        ]),
      ]),
      el('div', { style: { marginTop: '12px' } }, [btn]),
      result,
    ]);
  }
}

function tag(text, color) {
  return el('span', {
    style: {
      display: 'inline-block', padding: '2px 10px', borderRadius: '999px',
      fontSize: '12px', border: '1px solid ' + color, color: color,
    },
  }, text);
}
