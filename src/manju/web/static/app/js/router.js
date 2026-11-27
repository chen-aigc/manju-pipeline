/**
 * 路由：用 URL hash 切页面。
 *
 * 为什么用 hash 而不是 history API：
 *   这是挂在 /static/app/index.html 下的子应用，没有服务端路由配合。
 *   history.pushState 改成 /logs 之后刷新会 404；
 *   hash（#/logs）永远请求同一个 index.html，刷新不会坏。
 */

const routes = new Map();
let current = null;
let onLeave = null;

// 注册一个路由（path → {title, group, render}）。
export function route(path, opts) {
  routes.set(path, opts || {});
}

// 跳到某个页面。已经在那一页就原地重渲染。
export function go(path) {
  if (location.hash === '#/' + path) {
    // 同一个页面再点一次也要重新渲染
    render();
  } else {
    location.hash = '#/' + path;
  }
}

// 当前 hash 对应的路径，不带前面的 #/。
export function currentPath() {
  const h = (location.hash || '').replace(/^#\/?/, '');
  return h || '';
}

async function render() {
  const path = currentPath();
  const r = routes.get(path);

  if (!r) {
    const first = routes.keys().next().value;
    if (first && first !== path) {
      location.hash = '#/' + first;
      return;
    }
    return;
  }

  // 离场钩子（用于停掉轮询、取消定时器）
  if (onLeave) {
    try { onLeave(); } catch (e) { /* 忽略 */ }
    onLeave = null;
  }

  current = path;
  renderNav();

  const view = document.querySelector('#view');
  if (!view) return;
  view.innerHTML = '';

  try {
    const cleanup = await r.render(view);
    if (typeof cleanup === 'function') onLeave = cleanup;
  } catch (e) {
    view.innerHTML = '';
    const box = document.createElement('div');
    box.className = 'panel';
    const h = document.createElement('h2');
    h.textContent = '页面加载失败';
    const p = document.createElement('p');
    p.className = 'muted';
    p.textContent = String(e && e.message ? e.message : e);
    box.appendChild(h);
    box.appendChild(p);
    view.appendChild(box);
  }
}

function renderNav() {
  const nav = document.querySelector('#nav');
  if (!nav) return;
  nav.innerHTML = '';

  // 按 group 聚合，折叠成几个入口。
  // 原来是把每个页面平铺成一个按钮，10 个页面就挤成两行、右边还被截掉。
  // 分组后固定 3~4 个入口，点开才看到子项。
  const groups = new Map();
  routes.forEach((opts, path) => {
    const g = opts.group || '其它';
    if (!groups.has(g)) groups.set(g, []);
    groups.get(g).push({ path, label: opts.label || path });
  });

  const closeAll = () => {
    nav.querySelectorAll('.nav-wrap.open')
      .forEach((w) => w.classList.remove('open'));
  };

  // 点导航之外的任何地方都收起菜单
  if (!nav.dataset.boundOutside) {
    nav.dataset.boundOutside = '1';
    document.addEventListener('click', closeAll);
  }

  groups.forEach((items, gname) => {
    const isCur = items.some((it) => it.path === current);

    const wrap = document.createElement('div');
    wrap.className = 'nav-wrap';

    const btn = document.createElement('button');
    btn.className = 'nav-group' + (isCur ? ' on' : '');
    btn.textContent = gname;
    btn.addEventListener('click', (e) => {
      e.stopPropagation();
      const wasOpen = wrap.classList.contains('open');
      closeAll();
      if (!wasOpen) wrap.classList.add('open');
    });

    const menu = document.createElement('div');
    menu.className = 'nav-menu';

    items.forEach((it) => {
      const b = document.createElement('button');
      b.textContent = it.label;
      if (it.path === current) b.classList.add('on');
      b.addEventListener('click', (e) => {
        e.stopPropagation();
        closeAll();
        go(it.path);
      });
      menu.appendChild(b);
    });

    wrap.appendChild(btn);
    wrap.appendChild(menu);
    nav.appendChild(wrap);
  });
}

// 启动路由：监听 hashchange，渲染首页。
export function start(defaultPath) {
  window.addEventListener('hashchange', render);
  if (!currentPath()) {
    location.hash = '#/' + (defaultPath || routes.keys().next().value || '');
    return;
  }
  render();
}
