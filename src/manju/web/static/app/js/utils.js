/**
 * 通用工具：DOM 选择、提示条、格式化、转义。
 */

export const $ = (s, root) => (root || document).querySelector(s);
export const $$ = (s, root) => Array.from((root || document).querySelectorAll(s));

/**
 * HTML 转义。
 *
 * 旧前端大量用 innerHTML 直接拼后端返回的字符串（项目名、日志内容、
 * 对话台词），只要内容里有 < 或引号就会破版，严重时是 XSS。
 * 新前端所有插值都过这个函数。
 */
export function esc(s) {
  if (s === null || s === undefined) return '';
  return String(s)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

let _toastTimer = null;
// 右下角弹一条提示，ms 毫秒后自动消失。
export function toast(msg, ms) {
  // 变量不能叫 el —— 会遮蔽本模块导出的 el() 元素创建函数
  const box = $('#toast');
  if (!box) return;
  box.textContent = String(msg);
  box.classList.add('show');
  if (_toastTimer) clearTimeout(_toastTimer);
  _toastTimer = setTimeout(() => box.classList.remove('show'), ms || 2400);
}

// 数字加千分位，可指定小数位。
export function fmtNum(n, digits) {
  if (n === null || n === undefined || isNaN(n)) return '—';
  return Number(n).toFixed(digits === undefined ? 4 : digits);
}

// 字节数转成人类可读（KB/MB/GB）。
export function fmtBytes(b) {
  if (!b && b !== 0) return '—';
  const u = ['B', 'KB', 'MB', 'GB'];
  let i = 0;
  let v = Number(b);
  while (v >= 1024 && i < u.length - 1) {
    v /= 1024;
    i += 1;
  }
  return v.toFixed(i === 0 ? 0 : 1) + ' ' + u[i];
}

// 时间戳转「MM-DD HH:mm」，解析失败返回原值。
export function fmtTime(ts) {
  if (!ts) return '—';
  const d = new Date(ts);
  if (isNaN(d.getTime())) return String(ts);
  const p = (n) => String(n).padStart(2, '0');
  return d.getFullYear() + '-' + p(d.getMonth() + 1) + '-' + p(d.getDate())
    + ' ' + p(d.getHours()) + ':' + p(d.getMinutes());
}

/**
 * 建元素。比 innerHTML 拼字符串安全，也比 createElement 一堆好写。
 *
 * el('div', {class: 'panel'}, [
 *   el('h2', {}, '标题'),
 *   el('p', {}, '正文'),
 * ])
 */
export function el(tag, attrs, children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const k in attrs) {
      const v = attrs[k];
      if (v === null || v === undefined || v === false) continue;
      if (k === 'class') node.className = v;
      else if (k === 'text') node.textContent = v;
      else if (k === 'html') node.innerHTML = v;
      else if (k.startsWith('on') && typeof v === 'function') {
        node.addEventListener(k.slice(2).toLowerCase(), v);
      } else if (k === 'style' && typeof v === 'object') {
        Object.assign(node.style, v);
      } else {
        node.setAttribute(k, v);
      }
    }
  }
  if (children !== undefined && children !== null) {
    const arr = Array.isArray(children) ? children : [children];
    arr.forEach((c) => {
      if (c === null || c === undefined || c === false) return;
      node.appendChild(typeof c === 'string' || typeof c === 'number'
        ? document.createTextNode(String(c))
        : c);
    });
  }
  return node;
}

/** 把节点数组挂到容器，先清空。 */
export function mount(container, children) {
  container.innerHTML = '';
  const arr = Array.isArray(children) ? children : [children];
  arr.forEach((c) => {
    if (c) container.appendChild(c);
  });
}

/** 表格：cols = [{key, label, fmt}]，rows = 对象数组 */
export function table(cols, rows, emptyText) {
  if (!rows || !rows.length) {
    return el('p', { class: 'muted' }, emptyText || '暂无数据');
  }
  const thead = el('thead', {}, [
    el('tr', {}, cols.map((c) => el('th', {}, c.label))),
  ]);
  const tbody = el('tbody', {}, rows.map((r) =>
    el('tr', {}, cols.map((c) => {
      const v = c.fmt ? c.fmt(r[c.key], r) : r[c.key];
      return el('td', {}, v === null || v === undefined ? '—' : String(v));
    }))));
  return el('div', { class: 'scroll-box' },
    [el('table', { class: 'tbl' }, [thead, tbody])]);
}
