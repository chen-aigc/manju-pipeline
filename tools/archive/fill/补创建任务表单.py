# -*- coding: utf-8 -*-
"""给新前端补「创建任务」表单 + 防连点。

背景：
    重构把旧前端 222 KB 拆成 27 个模块时，job 页只搬了「看任务」，
    「新建任务」的表单漏了。api.js 里有 Jobs.submit() 但没任何页面调用它，
    结果就是新前端根本没法创建任务。

这个补丁做三件事：
    1. job 页顶部加「新建任务」面板
       —— 项目（datalist 可选已有 / 可输入新的）、集数、连续几集、镜头数、剧情
    2. 提交时禁用按钮 + 置 submitting 标志
       —— 防连点。后端虽然有防重复（同集会 409），
          但前端这一层能让用户立刻看到反应，不用等一个来回。
    3. 提交成功后刷新列表并选中新任务
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\views\job.js")
t = P.read_text(encoding="utf-8")
n = 0


def rep(old, new, label):
    global t, n
    if old not in t:
        print("  ❌ %s" % label)
        return False
    t = t.replace(old, new, 1)
    n += 1
    print("  ✅ %s" % label)
    return True


# ---------- 1. import 加 Projects ----------
rep("import { Jobs, Logs } from '../api.js';",
    "import { Jobs, Logs, Projects } from '../api.js';",
    "import 加 Projects")

# ---------- 2. state 加表单和提交标志 ----------
rep("""  const state = {
    jobs: [],
    current: null,     // 当前查看的任务详情
    queue: null,
    timer: null,
    stop: false,
  };""",
    """  const state = {
    jobs: [],
    current: null,     // 当前查看的任务详情
    queue: null,
    timer: null,
    stop: false,
    submitting: false, // 防连点：提交中不再接受第二次点击
    projects: [],      // 已有项目名（给 datalist 用）
    // 表单值放在 state 里，这样轮询重绘时不会把用户输入清掉
    form: {
      project: '',
      chapter: 1,
      count: 1,
      target_shots: 40,
      topic: '',
    },
  };""",
    "state 加 form / submitting / projects")

# ---------- 3. 布局加创建面板 ----------
rep("""  // ---- 布局骨架 ----
  const headPanel = el('div', { class: 'panel' });""",
    """  // ---- 布局骨架 ----
  const createPanel = el('div', { class: 'panel' });
  const headPanel = el('div', { class: 'panel' });""",
    "布局加 createPanel")

rep("""  mount(view, [
    headPanel, stagePanel,""",
    """  mount(view, [
    createPanel,
    headPanel, stagePanel,""",
    "mount 加 createPanel")

# ---------- 4. renderAll 里加 renderCreate ----------
rep("""  function renderAll() {
    renderHead();""",
    """  function renderAll() {
    renderCreate();
    renderHead();""",
    "renderAll 加 renderCreate")

# ---------- 5. 首次加载时顺便取项目列表 ----------
rep("""  // ---- 首次加载 ----
  await refreshAll();""",
    """  // ---- 首次加载 ----
  try {
    const ps = await Projects.list();
    state.projects = Array.isArray(ps)
      ? ps.map((p) => (typeof p === 'string' ? p : (p && p.name) || ''))
        .filter(Boolean)
      : [];
  } catch (e) { /* 取不到项目列表不影响创建（可以手输新项目名） */ }

  await refreshAll();""",
    "首次加载取项目列表")

# ---------- 6. 加 renderCreate + submitJob ----------
CREATE = '''
  // ---- 新建任务 ----
  //
  // 这段是从旧前端补回来的。拆分时只搬了「看任务」，「建任务」漏了，
  // 导致新前端根本没法创建任务（api.js 里 Jobs.submit 一直没人调）。
  function renderCreate() {
    const f = state.form;

    const proj = el('input', {
      type: 'text',
      list: 'job-project-list',
      placeholder: '选已有的，或输入新项目名',
      value: f.project,
      style: { width: '220px' },
      oninput: (e) => { f.project = e.target.value; },
    });
    const datalist = el('datalist', { id: 'job-project-list' },
      state.projects.map((p) => el('option', { value: p })));

    const chapter = el('input', {
      type: 'number', min: '1', max: '999', value: String(f.chapter),
      style: { width: '80px' },
      oninput: (e) => { f.chapter = Math.max(1, Number(e.target.value) || 1); },
    });
    const count = el('input', {
      type: 'number', min: '1', max: '30', value: String(f.count),
      style: { width: '70px' },
      oninput: (e) => {
        f.count = Math.max(1, Math.min(30, Number(e.target.value) || 1));
      },
    });
    const shots = el('input', {
      type: 'number', min: '1', max: '200', value: String(f.target_shots),
      style: { width: '80px' },
      oninput: (e) => {
        f.target_shots = Math.max(1, Math.min(200, Number(e.target.value) || 40));
      },
    });
    const topic = el('textarea', {
      placeholder: '这一集的剧情：谁在什么地方做了什么，想要什么结果（留空则由 AI 生成）',
      rows: '2',
      style: { width: '100%', boxSizing: 'border-box', resize: 'vertical' },
      oninput: (e) => { f.topic = e.target.value; },
    }, f.topic);

    // 成本粗估：只给出图的钱，视频和配音按实际用量另算
    const hint = el('span', { class: 'muted', style: { fontSize: '12px' } }, '');

    const btn = el('button', {
      class: 'btn primary',
      onclick: () => submitJob(btn, hint),
    }, '开始生成');

    function updateHint() {
      const n2 = Math.max(1, f.count | 0);
      const s2 = Math.max(1, f.target_shots | 0);
      hint.textContent = '预计 ' + (n2 * s2) + ' 个镜头'
        + (n2 > 1 ? '（连续 ' + n2 + ' 集）' : '');
    }
    updateHint();
    [chapter, count, shots].forEach((x) => x.addEventListener('input', updateHint));

    mount(createPanel, [
      el('h2', {}, '新建任务'),
      el('div', {
        style: {
          display: 'flex', gap: '12px', flexWrap: 'wrap',
          alignItems: 'center', marginBottom: '10px',
        },
      }, [
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['项目', proj, datalist]),
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['集数', chapter]),
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['连续', count, '集']),
        el('label', { style: { display: 'flex', gap: '4px', alignItems: 'center' } },
          ['镜头数', shots]),
      ]),
      topic,
      el('div', {
        style: {
          display: 'flex', gap: '12px', alignItems: 'center', marginTop: '10px',
        },
      }, [btn, hint]),
    ]);
  }

  async function submitJob(btn, hint) {
    // 防连点：第一次点就把标志立起来，后面的点击直接忽略。
    // 后端也有防重复（同项目同集会 409），但这一层让用户立刻看到「在提交」，
    // 不用等一个网络来回才发现重复。
    if (state.submitting) return;

    const f = state.form;
    const project = String(f.project || '').trim();
    if (!project) {
      toast('先填个项目名');
      return;
    }
    if (project.startsWith('_') || project.startsWith('.')) {
      toast('项目名不能以下划线或点开头（那是系统保留的）');
      return;
    }
    const count = Math.max(1, Math.min(30, f.count | 0));
    const startCh = Math.max(1, f.chapter | 0);

    if (count > 1) {
      const ok = confirm(
        '将连续生成《' + project + '》第 ' + startCh + ' 到 '
        + (startCh + count - 1) + ' 集，共 ' + count + ' 集。\\n'
        + '按每集 ' + (f.target_shots | 0) + ' 个镜头估算，可能要跑很久。\\n\\n'
        + '确定开始吗？');
      if (!ok) return;
    }

    state.submitting = true;
    btn.disabled = true;
    const oldText = btn.textContent;
    btn.textContent = '提交中…';
    if (hint) hint.textContent = '正在提交…';

    try {
      const body = {
        project: project,
        chapter: startCh,
        count: count,
        target_shots: Math.max(1, Math.min(200, f.target_shots | 0)),
      };
      if (f.topic && f.topic.trim()) body.topic = f.topic.trim();

      const job = await Jobs.submit(body);
      toast('任务已提交：' + (job && job.id ? job.id : ''));
      // 刷新列表并切到新任务
      state.current = null;
      await refreshAll();
      if (job && job.id) await selectJob(job.id, true);
    } catch (e) {
      // 409 是「已经有任务在跑」，把后端的话原样给用户
      toast('提交失败：' + (e && e.message ? e.message : e), 6000);
    } finally {
      state.submitting = false;
      btn.disabled = false;
      btn.textContent = oldText;
    }
  }
'''

# 插在 renderAll 之后
rep("""  // ---- 渲染 ----
  function renderAll() {
    renderCreate();
    renderHead();
    renderStages();
    renderCost();
    renderEvents();
    renderQueue();
    renderList();
  }
""",
    """  // ---- 渲染 ----
  function renderAll() {
    renderCreate();
    renderHead();
    renderStages();
    renderCost();
    renderEvents();
    renderQueue();
    renderList();
  }
""" + CREATE,
    "插入 renderCreate + submitJob")

P.write_text(t, encoding="utf-8")
print()
print("共改 %d 处" % n)
