# -*- coding: utf-8 -*-
"""把 3D 和电台接入编排层（作为可选环节）。

设计：
    3D 和电台都是「可选环节」，不影响主流程（七阶段）。
    通过独立入口调用，不进 orchestrator.run() 的主链。

新增：
    Orchestrator.render_3d()     渲染一个 3D 镜头
    Orchestrator.render_radio()  渲染一期电台
"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

P = r'D:\deepseek文件区\manju\src\manju\core\orchestrator.py'
t = io.open(P, encoding='utf-8').read()
orig = len(t)

NEW_METHODS = '''
    # ---------------- 扩展能力：3D / 电台 ----------------
    def render_3d(self, scene, camera, spec=None, out_name="3d"):
        """渲染一个 3D 镜头（可选环节，不影响主流程）。

        Args:
            scene:   SceneAsset
            camera:  CameraPath
            spec:    RenderSpec（None 用默认）
            out_name: 输出子目录名

        Returns:
            Scene3DResult
        """
        from .extensions import RenderSpec
        from ..plugins import base as pbase

        pv = self._pick_ext("scene3d")
        if spec is None:
            spec = RenderSpec()

        out_dir = self.chapter_dir / "3d" / out_name
        out_dir.mkdir(parents=True, exist_ok=True)

        print("[3D] 场景=%s 引擎=%s 分辨率=%dx%d 时长=%.1fs"
              % (scene.name, spec.engine, spec.width, spec.height,
                 camera.duration_sec))

        t0 = time.time()
        try:
            res = pv.render(scene, camera, spec, out_dir)
        except pbase.ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise pbase.ProviderError(
                "3D 渲染失败：%r" % exc, provider=getattr(pv, "name", "?"))

        elapsed = time.time() - t0
        frames = res.data.get("frames", 0) if res.data else 0
        print("[3D] 完成 %d 帧 %.1f 秒 → %s"
              % (frames, elapsed, res.frames_dir or res.video))

        self._record("scene3d", getattr(pv, "name", "?"),
                     res.cost or Cost.zero(), elapsed=elapsed)
        self._spend("scene3d", shot_idx=None,
                    amount=float(getattr(res.cost, "yuan", 0) or 0))

        return res

    def render_radio(self, script, out_name="radio"):
        """渲染一期电台（可选环节，不影响主流程）。

        Args:
            script: RadioScript

        Returns:
            RadioResult
        """
        from ..plugins import base as pbase

        pr = self._pick_ext("radio")
        out_dir = self.chapter_dir / "radio" / out_name
        out_dir.mkdir(parents=True, exist_ok=True)

        segs = len(script.segments)
        est = script.total_duration_estimate()
        print("[电台] 《%s》%d 段，预估 %.1f 秒"
              % (script.title or "未命名", segs, est))

        t0 = time.time()
        try:
            res = pr.render(script, out_dir)
        except pbase.ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise pbase.ProviderError(
                "电台渲染失败：%r" % exc, provider=getattr(pr, "name", "?"))

        elapsed = time.time() - t0
        if res.audio:
            print("[电台] 完成 %.1f 秒 → %s" % (res.duration, res.audio))
            self.state.set_item("radio", state.ItemStatus.OK,
                                path=str(res.audio))
        else:
            print("[电台] 已导出清单（人工处理）→ %s" % out_dir)
            self.state.set_item("radio", state.ItemStatus.DEGRADED,
                                path=str(out_dir), note="等待人工处理")

        self._record("radio", getattr(pr, "name", "?"),
                     res.cost or Cost.zero(), elapsed=elapsed)
        self._spend("radio", shot_idx=None,
                    amount=float(getattr(res.cost, "yuan", 0) or 0))

        return res

    def _pick_ext(self, kind):
        """取扩展类插件（3d / radio），优先用已指定的，其次自动选。"""
        if kind in self._providers:
            from ..plugins import registry
            cls = registry.get_class(kind, self._providers[kind])
            if cls is None:
                raise RuntimeError("%s/%s 不存在"
                                   % (kind, self._providers[kind]))
            return cls()
        from ..plugins import registry
        registry.load_all()
        return registry.pick(kind)
'''

# 插在 _existing_pack 方法后面
ANCHOR = '''    def _existing_pack(self):
        p = self.chapter_dir / "pack"
        return p if p.exists() else None
'''

if ANCHOR in t:
    t = t.replace(ANCHOR, ANCHOR + NEW_METHODS, 1)
    print("✅ 已插入 render_3d / render_radio / _pick_ext")
else:
    print("⚠️ 找不到锚点 _existing_pack")

io.open(P, 'w', encoding='utf-8').write(t)
print("orchestrator.py: %d -> %d 行" % (orig, len(t)))
