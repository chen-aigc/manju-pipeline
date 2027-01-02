# -*- coding: utf-8 -*-
"""webapp.py（Streamlit 面板脚本）冒烟测试。

用假的 streamlit 模块注入 sys.modules，再 runpy 执行整个脚本，
记录组件调用与返回值，不启动 Streamlit、不连 ComfyUI、不写真实项目目录。
"""
import runpy
import sys
import time
import types
from pathlib import Path

import pytest

from manju import cli, config, image_gen, pipeline, queue_tasks, video

WEBAPP = Path(__file__).resolve().parent.parent / "src" / "manju" / "webapp.py"
TOPIC = "这一集要改编的内容（小说片段，或一句话主题）"
CHARS = "角色"
MOCK_LABEL = "使用内置示例脚本（不调大模型，纯测试链路）"
COMFY_LABEL = "调用 ComfyUI 生图（取消勾选则用占位图）"


class _Rerun(Exception):
    pass


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class _Col:
    def __init__(self, st, idx):
        self.st = st
        self.idx = idx

    def metric(self, label, value, *a, **k):
        self.st._rec("metric", label, value)

    def slider(self, label, mn, mx, value, *a, **k):
        self.st._rec("slider", label, mn, mx, value)
        return self.st.answers.get(label, value)

    def number_input(self, label, mn, mx, value, *a, **k):
        self.st._rec("number_input", label, mn, mx, value)
        return self.st.answers.get(label, value)

    def __enter__(self):
        self.st._rec("col_enter", self.idx)
        return self

    def __exit__(self, *a):
        return False


class _Placeholder:
    def __init__(self, st):
        self.st = st

    def container(self):
        return _Ctx()


class _FakeSt(types.ModuleType):
    """记录全部组件调用；answers 按组件标签配置返回值。"""

    def __init__(self):
        super().__init__("streamlit")
        self.answers = {}
        self.calls = []
        self.session_state = {}

    def _rec(self, name, *a, **k):
        self.calls.append((name, a, k))

    def find(self, name):
        return [c for c in self.calls if c[0] == name]

    def texts(self, name):
        return [c[1][0] for c in self.calls if c[0] == name and c[1]]

    # ---- 组件
    def set_page_config(self, **k):
        self._rec("set_page_config", **k)

    def markdown(self, body, **k):
        self._rec("markdown", body, **k)

    def divider(self):
        self._rec("divider")

    def subheader(self, text, **k):
        self._rec("subheader", text, **k)

    def caption(self, text, **k):
        self._rec("caption", text, **k)

    def warning(self, text, **k):
        self._rec("warning", text, **k)

    def error(self, text, **k):
        self._rec("error", text, **k)

    def success(self, text, **k):
        self._rec("success", text, **k)

    def info(self, text, **k):
        self._rec("info", text, **k)

    def columns(self, spec):
        n = spec if isinstance(spec, int) else len(spec)
        self._rec("columns", spec)
        return [_Col(self, i) for i in range(n)]

    def expander(self, label):
        self._rec("expander", label)
        return _Ctx()

    def radio(self, label, options, **k):
        self._rec("radio", label, list(options), k.get("index"))
        if label in self.answers:
            return self.answers[label]
        return options[k.get("index", 0) or 0]

    def selectbox(self, label, options, **k):
        opts = list(options)
        self._rec("selectbox", label, opts)
        if label in self.answers:
            return self.answers[label]
        return opts[0] if opts else None

    def text_input(self, label, value="", **k):
        self._rec("text_input", label, value)
        return self.answers.get(label, value)

    def text_area(self, label, value="", **k):
        self._rec("text_area", label, value)
        return self.answers.get(label, value)

    def checkbox(self, label, value=False, **k):
        self._rec("checkbox", label, value, k.get("key"))
        return self.answers.get(label, value)

    def button(self, label, **k):
        self._rec("button", label)
        return bool(self.answers.get(label, False))

    def slider(self, label, mn, mx, value, **k):
        self._rec("slider", label, mn, mx, value)
        return self.answers.get(label, value)

    def number_input(self, label, mn, mx, value, **k):
        self._rec("number_input", label, mn, mx, value)
        return self.answers.get(label, value)

    def progress(self, value, **k):
        self._rec("progress", value, k.get("text"))

    def empty(self):
        self._rec("empty")
        return _Placeholder(self)

    def rerun(self):
        self._rec("rerun")
        raise _Rerun()

    def video(self, path, **k):
        self._rec("video", path)

    def dataframe(self, rows, **k):
        self._rec("dataframe", rows, **k)


@pytest.fixture
def fake_st(monkeypatch):
    st = _FakeSt()
    monkeypatch.setitem(sys.modules, "streamlit", st)

    def run(answers=None, tid=None):
        st.answers = dict(answers or {})
        if tid is not None:
            st.session_state["tid"] = tid
        runpy.run_path(str(WEBAPP), run_name="webapp_smoke")
        return st

    st.run = run
    return st


@pytest.fixture
def env(tmp_path, monkeypatch):
    """临时项目目录 + 关掉真实外部状态。"""
    projects = tmp_path / "projects"
    projects.mkdir(exist_ok=True)
    monkeypatch.setattr(config, "PROJECTS_DIR", projects)
    monkeypatch.setattr(config, "LLM_API_KEY", "")
    monkeypatch.setattr(config, "LLM_MODEL", "model-x")
    monkeypatch.setattr(config, "FEISHU_WEBHOOK", "")
    monkeypatch.setattr(image_gen, "is_alive", lambda: False)
    monkeypatch.setattr(video, "best_encoder", lambda: "libx264")
    monkeypatch.setattr(queue_tasks, "list_tasks", lambda project=None, limit=50: [])
    monkeypatch.setattr(queue_tasks, "get", lambda tid: None)
    return projects


class TestDefaultRender:
    def test_no_projects_no_llm(self, fake_st, env):
        st = fake_st.run()

        assert st.find("set_page_config")[0][2]["page_title"] == "漫剧 AI 工厂"
        metrics = [c[1] for c in st.find("metric")]
        assert metrics == [("大模型", "未配置"), ("ComfyUI", "离线"), ("编码器", "libx264"), ("飞书", "未配置")]
        assert any("LLM_API_KEY" in t for t in st.texts("warning"))
        assert "还没有任务。点左边「一键生成」开始。" in st.texts("info")
        assert "暂无成片" in st.texts("caption")
        assert "暂无记录" in st.texts("caption")
        assert not st.find("video") and not st.find("dataframe") and not st.find("progress")
        # 没有项目目录时默认「新建项目」，章节号默认 0
        radio = st.find("radio")[0]
        assert radio[1][1] == ["新建项目", "已有项目"] and radio[1][2] == 0
        assert st.find("number_input")[0][1][3] == 0
        # 默认展示示例角色设定
        chars_call = next(c for c in st.find("text_area") if c[1][0] == CHARS)
        assert "林越" in chars_call[1][1] and "老者" in chars_call[1][1]

    def test_existing_projects_switch_radio_and_llm_metric(self, fake_st, env, monkeypatch):
        (env / "剧B").mkdir()
        (env / "剧A").mkdir()
        monkeypatch.setattr(config, "LLM_API_KEY", "sk-x")
        monkeypatch.setattr(image_gen, "is_alive", lambda: True)
        monkeypatch.setattr(video, "best_encoder", lambda: "h264_nvenc")
        monkeypatch.setattr(config, "FEISHU_WEBHOOK", "https://hook")

        st = fake_st.run()

        metrics = [c[1] for c in st.find("metric")]
        assert metrics == [("大模型", "model-x"), ("ComfyUI", "在线"), ("编码器", "h264_nvenc"), ("飞书", "已配置")]
        assert not st.find("warning")
        # 有项目时默认选中「已有项目」并列出排序后的项目
        radio = st.find("radio")[0]
        assert radio[1][2] == 1
        sel = st.find("selectbox")[0]
        assert sel[1][0] == "选择项目" and sel[1][1] == ["剧A", "剧B"]
        # LLM 已配置时默认不勾选示例脚本，ComfyUI 在线默认勾选生图
        checks = {c[1][0]: c[1][1] for c in st.find("checkbox")}
        assert checks[MOCK_LABEL] is False
        assert checks[COMFY_LABEL] is True


class TestProgressAndPreview:
    def test_finished_task_video_preview_and_history(self, fake_st, env, monkeypatch):
        proj = env / "剧A"
        (proj / "chapter_01").mkdir(parents=True)
        mp4 = proj / "chapter_01" / "chapter_01.mp4"
        mp4.write_bytes(b"x" * 2048)
        tasks = [
            {"id": "t1", "status": "success", "stage": "完成", "progress": 100,
             "created_at": "2027-01-02 10:00:00", "result": r"D:\out\chapter_01.mp4", "error": ""},
            {"id": "t2", "status": "failed", "stage": "失败", "progress": 20,
             "created_at": "2027-01-02 09:00:00", "result": "", "error": "E" * 100},
        ]
        seen = {}

        def fake_list(project=None, limit=50):
            seen["list"] = (project, limit)
            return tasks

        def fake_get(tid):
            seen["get"] = tid
            return {"id": tid, "status": "success", "stage": "完成", "progress": 100}

        monkeypatch.setattr(queue_tasks, "list_tasks", fake_list)
        monkeypatch.setattr(queue_tasks, "get", fake_get)

        st = fake_st.run({"项目": "已有项目", "选择项目": "剧A", "选择成片": mp4}, tid="t1")

        assert seen["list"] == ("剧A", 20)
        assert seen["get"] == "t1"
        prog = st.find("progress")
        assert prog and prog[0][1] == (100, "success · 完成")
        assert "还没有任务。点左边「一键生成」开始。" not in st.texts("info")
        vids = st.find("video")
        assert vids and vids[0][1][0] == str(mp4)
        assert any("路径：" in t for t in st.texts("caption"))
        rows = st.find("dataframe")[0][1][0]
        assert len(rows) == 2
        assert rows[0]["任务ID"] == "t1" and rows[0]["结果"] == "chapter_01.mp4"
        assert rows[1]["结果"] == "E" * 60


class TestRunningTaskAutoRefresh:
    def test_running_triggers_sleep_and_rerun(self, fake_st, env, monkeypatch):
        sleeps = []
        monkeypatch.setattr(time, "sleep", lambda s: sleeps.append(s))
        monkeypatch.setattr(queue_tasks, "get",
                            lambda tid: {"id": tid, "status": "running", "stage": "生成画面", "progress": 55})

        with pytest.raises(_Rerun):
            fake_st.run({}, tid="t9")

        assert sleeps == [2]
        prog = fake_st.find("progress")
        assert prog and prog[0][1] == (55, "running · 生成画面")
        # 自动刷新勾选框已渲染（默认勾选）
        assert any(c[1][0] == "自动刷新" for c in fake_st.find("checkbox"))


class TestSubmitFlow:
    def test_empty_name_and_empty_topic_errors(self, fake_st, env):
        st = fake_st.run({"项目名称": "  ", "🚀 一键生成": True})
        assert "项目名不能为空" in st.texts("error")
        assert "tid" not in st.session_state

        st2 = fake_st.run({"项目名称": "剧X", "🚀 一键生成": True, TOPIC: "",
                           MOCK_LABEL: False})
        assert "请填写要改编的内容" in st2.texts("error")
        assert "tid" not in st2.session_state

    def test_submit_exception_shows_error(self, fake_st, env, monkeypatch):
        def boom(*a, **k):
            raise RuntimeError("该项目已有任务在跑：abc")

        monkeypatch.setattr(queue_tasks, "submit", boom)
        st = fake_st.run({"项目名称": "剧X", "🚀 一键生成": True, TOPIC: "一段小说", MOCK_LABEL: True})
        errs = st.texts("error")
        assert errs and "提交失败" in errs[0] and "已有任务在跑" in errs[0]
        assert "tid" not in st.session_state

    def test_submit_creates_job_and_job_runs_mock_pipeline(self, fake_st, env, monkeypatch):
        calls = {}

        class FakeMemory:
            def __init__(self):
                self.data = {"plot": {"chapter": 3}}
                self.chars = []

            def ensure_character(self, name, appearance):
                self.chars.append((name, appearance))

            def save(self):
                calls["memory_saved"] = True

        class FakeProject:
            def __init__(self, name):
                calls["project"] = name
                self.memory = FakeMemory()

        monkeypatch.setattr(pipeline, "Project", FakeProject)
        submitted = {}

        def fake_submit(project, fn, *args, **kwargs):
            submitted.update(project=project, fn=fn, args=args, kwargs=kwargs)
            return "tid-9"

        monkeypatch.setattr(queue_tasks, "submit", fake_submit)

        st = fake_st.run({"项目名称": "剧Z", "🚀 一键生成": True, TOPIC: "主角穿越成废柴少爷",
                          MOCK_LABEL: True, COMFY_LABEL: False,
                          CHARS: "林越 = 黑发少年\n老者 = 白发黑袍\n无等号行"})

        assert calls["project"] == "剧Z" and calls["memory_saved"]
        assert st.session_state["tid"] == "tid-9"
        assert submitted["project"] == "剧Z"
        assert submitted["kwargs"] == {"text": "主角穿越成废柴少爷", "chapter": None, "shots": 8,
                                       "mock": True, "comfy": False}
        assert any("任务已提交：tid-9" in t for t in st.texts("success"))

        # 执行提交的 job 回调（mock 分支：不调 step_script）
        stages, events = [], []
        monkeypatch.setattr(queue_tasks, "stage", lambda tid, name, progress=None: stages.append((tid, name, progress)))
        monkeypatch.setattr(cli, "mock_script", lambda proj, ch: events.append(("mock_script", ch)))
        monkeypatch.setattr(pipeline, "step_script",
                            lambda *a, **k: (_ for _ in ()).throw(AssertionError("mock 分支不应调 step_script")))
        monkeypatch.setattr(pipeline, "step_audio", lambda proj, ch: events.append(("audio", ch)))
        monkeypatch.setattr(pipeline, "step_images", lambda proj, ch, use_comfy=False: events.append(("images", ch, use_comfy)))
        monkeypatch.setattr(pipeline, "step_render", lambda proj, ch: events.append(("render", ch)) or "out.mp4")

        result = submitted["fn"]("tid-9", *submitted["args"], **submitted["kwargs"])
        assert result == "out.mp4"
        assert stages == [("tid-9", "生成脚本", 10), ("tid-9", "合成配音", 35),
                          ("tid-9", "生成画面", 55), ("tid-9", "渲染成片", 80)]
        # chapter=None 自动递增：plot.chapter=3 → 4
        assert events == [("mock_script", 4), ("audio", 4), ("images", 4, False), ("render", 4)]

    def test_submit_job_runs_real_script_branch(self, fake_st, env, monkeypatch):
        chars = []

        class FakeMemory:
            def __init__(self):
                self.data = {"plot": {"chapter": 0}}

            def ensure_character(self, name, appearance):
                chars.append((name, appearance))

            def save(self):
                pass

        class FakeProject:
            def __init__(self, name):
                self.name = name
                self.memory = FakeMemory()

        monkeypatch.setattr(pipeline, "Project", FakeProject)
        submitted = {}
        monkeypatch.setattr(queue_tasks, "submit",
                            lambda project, fn, *a, **k: submitted.update(project=project, fn=fn, args=a, kwargs=k) or "tid-1")
        monkeypatch.setattr(queue_tasks, "stage", lambda *a, **k: None)
        events = []
        monkeypatch.setattr(pipeline, "step_script", lambda proj, text, ch, shots: events.append(("script", text, ch, shots)))
        monkeypatch.setattr(pipeline, "step_audio", lambda proj, ch: events.append(("audio", ch)))
        monkeypatch.setattr(pipeline, "step_images", lambda proj, ch, use_comfy=False: events.append(("images", ch, use_comfy)))
        monkeypatch.setattr(pipeline, "step_render", lambda proj, ch: events.append(("render", ch)) or Path("out.mp4"))

        st = fake_st.run({"项目名称": "剧Y", "🚀 一键生成": True, TOPIC: "主题内容",
                          MOCK_LABEL: False, CHARS: "林越 = 黑发少年\n无等号行\n苏离 = 白衣"})
        assert st.session_state["tid"] == "tid-1"
        assert chars == [("林越", "黑发少年"), ("苏离", "白衣")]

        submitted["fn"]("tid-1", *submitted["args"], **submitted["kwargs"])
        assert events == [("script", "主题内容", 1, 8), ("audio", 1), ("images", 1, False), ("render", 1)]
