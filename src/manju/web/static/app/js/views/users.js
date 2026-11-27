/**
 * 用户页：谁能用这套系统、各自什么权限。
 *
 * 这个页面有两个区块：
 *
 *   1. 鉴权开关（顶部的横条）
 *      决定「访问这套系统要不要登录」。
 *      关着的时候中间件把所有人当本机管理员放行，
 *      适合本地一个人用、反复跑测试；开着就必须登录。
 *      切换后立刻生效，但当前浏览器已经建立的会话不受影响 ——
 *      所以开启后建议刷新一次页面，才能走到真正的登录流程。
 *
 *   2. 用户列表（只读）
 *      增删用户、改密码是有风险的操作，走接口时要求管理员权限，
 *      不在这个页面提供 —— 避免「点错一下就给自己降权了」。
 */
import { Auth, Users } from '../api.js';
import { el, mount, table, fmtTime, toast } from '../utils.js';

// 渲染 用户页：谁能用这套系统、各自什么权限
export async function render(view) {
  const state = { data: null, authOn: false, busy: false };

  const head = el('div', { class: 'panel' });
  const list = el('div', { class: 'panel' });
  mount(view, [head, list]);

  await load();

  async function load() {
    // 两个请求并行：用户列表 + 鉴权状态。
    // 鉴权状态单独一个接口，因为 /api/users 在鉴权开启且未登录时会 401，
    // 那时候至少还能把状态读出来告诉用户「要登录」。
    const [usersRes, authRes] = await Promise.allSettled([
      Users.list(),
      Auth.status(),
    ]);

    if (usersRes.status === 'fulfilled') {
      state.data = usersRes.value;
    } else {
      state.data = null;
      // 401 是「鉴权开着但没登录」，属于正常情况，不当作错误弹窗
      const msg = String(usersRes.reason && usersRes.reason.message || '');
      if (!msg.includes('401')) toast('读取用户失败：' + msg);
    }

    if (authRes.status === 'fulfilled') {
      state.authOn = !!(authRes.value && authRes.value.enabled);
    }

    renderAll();
  }

  function renderAll() {
    renderHead();
    renderList();
  }

  function renderHead() {
    const d = state.data || {};
    const users = d.users || [];
    const enabled = users.filter((u) => !u.disabled).length;

    mount(head, [
      el('div', {
        style: { display: 'flex', alignItems: 'center', gap: '10px',
                 flexWrap: 'wrap' },
      }, [
        el('h2', { style: { margin: '0' } }, '用户'),
        el('button', { class: 'ghost', onclick: () => load() }, '刷新'),
      ]),
      renderAuthSwitch(),
      el('div', {
        style: { display: 'grid',
                 gridTemplateColumns: 'repeat(auto-fit,minmax(140px,1fr))',
                 gap: '14px', marginTop: '12px' },
      }, [
        kv('总数', String(users.length)),
        kv('启用', String(enabled),
          enabled === users.length ? 'var(--accent)' : 'var(--warn)'),
        kv('禁用', String(users.length - enabled),
          users.length - enabled ? 'var(--err)' : 'inherit'),
      ]),
    ]);
  }

  /**
   * 鉴权开关那一行。
   *
   * 关 → 本机模式，谁访问都是管理员（方便测试、单机自用）
   * 开 → 必须登录，未登录请求一律 401；越权 403
   *
   * 这里刻意做成「点一下就切」，不弹二次确认 ——
   * 因为它有明确的视觉反馈（状态字变色）+ 可随时点回来，
   * 而且真要出问题（比如把自己锁外面），改 _users.json 也能救回来。
   */
  function renderAuthSwitch() {
    const on = state.authOn;
    const tone = on ? 'var(--accent)' : 'var(--warn)';
    const label = on ? '已开启（需要登录）' : '已关闭（本机模式，无需登录）';

    return el('div', {
      style: {
        display: 'flex', alignItems: 'center', gap: '12px',
        flexWrap: 'wrap', marginTop: '12px',
        padding: '10px 14px', borderRadius: '8px',
        background: on ? 'rgba(35,160,110,0.08)' : 'rgba(220,150,40,0.10)',
        border: '1px solid ' + (on ? 'rgba(35,160,110,0.28)'
                                  : 'rgba(220,150,40,0.30)'),
      },
    }, [
      el('span', { style: { fontWeight: '600' } }, '登录鉴权'),
      el('span', { style: { color: tone, fontWeight: '600' } }, label),
      el('button', {
        class: on ? 'ghost' : '',
        disabled: state.busy,
        onclick: () => toggleAuth(!on),
      }, state.busy ? '切换中…' : (on ? '关闭鉴权' : '开启鉴权')),
      el('span', {
        class: 'muted', style: { fontSize: '12px', flexBasis: '100%' },
      }, on
        ? '开启后访问需要登录。当前浏览器已登录的会话继续有效；'
          + '其他人再访问会被要求登录。'
        : '关闭后任何人都能直接进来，只能用于本机/内网可信环境。'),
    ]);
  }

  async function toggleAuth(next) {
    if (state.busy) return;
    state.busy = true;
    renderHead();
    try {
      const r = await Auth.setEnabled(next);
      state.authOn = !!(r && r.enabled);
      toast(state.authOn ? '鉴权已开启' : '鉴权已关闭');
      // 开关翻转后，用户列表的可见性可能变化（开启后未登录会 401），
      // 所以整体重新拉一次，而不是只改本地状态
      await load();
    } catch (e) {
      toast('切换失败：' + (e.message || e));
    } finally {
      state.busy = false;
      renderHead();
    }
  }

  function renderList() {
    const d = state.data || {};
    const users = d.users || [];

    if (!users.length) {
      mount(list, [
        el('h2', {}, '用户列表'),
        el('p', { class: 'muted' },
          state.authOn
            ? '没有读到用户（可能是未登录或权限不足）'
            : '还没有用户'),
      ]);
      return;
    }

    const rows = users.map((u) => ({
      name: u.name,
      display: u.display || '—',
      role: roleText(u.role),
      status: u.disabled ? '已禁用' : '启用',
      must: u.must_change ? '需改密' : '—',
      created: fmtTime(u.created_at),
      last: fmtTime(u.last_login),
      _disabled: !!u.disabled,
    }));

    const tbl = table([
      { key: 'name', label: '账号' },
      { key: 'display', label: '显示名' },
      { key: 'role', label: '角色' },
      { key: 'status', label: '状态' },
      { key: 'must', label: '首次登录' },
      { key: 'created', label: '创建时间' },
      { key: 'last', label: '最后登录' },
    ], rows, '没有用户');

    tbl.querySelectorAll('tbody tr').forEach((tr, i) => {
      const r = rows[i];
      if (!r) return;
      const tdStatus = tr.children[3];
      if (tdStatus) {
        tdStatus.style.fontWeight = '600';
        tdStatus.style.color = r._disabled ? 'var(--err)' : 'var(--accent)';
      }
    });

    mount(list, [
      el('h2', {}, '用户列表'),
      el('p', { class: 'muted', style: { fontSize: '12px' } },
        '角色说明：管理员 = 全部权限；操作员 = 能跑任务、改素材，'
        + '不能动系统设置和用户；观察员 = 只能看。'),
      tbl,
    ]);
  }
}

function roleText(r) {
  const m = { admin: '管理员', operator: '操作员', viewer: '观察员' };
  return m[r] || String(r || '—');
}

function kv(k, v, color) {
  return el('div', {}, [
    el('label', {}, k),
    el('div', {
      style: { fontSize: '16px', fontWeight: '600', color: color || 'inherit' },
    }, String(v)),
  ]);
}
