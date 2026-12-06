# -*- coding: utf-8 -*-
"""扩展渲染：3D 与电台。

不属于主管线，依赖外部程序（blender / ffmpeg）；
不可用时返回明确错误，不能崩掉整条流水线。"""

import time
from .. import state
from ..cost import Cost
from ...plugins import base as pbase


class ExtrasMixin:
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
        from ..extensions import RenderSpec

        pv = self._pick_ext("scene3d")
        if spec is None:
            spec = RenderSpec()

        out_dir = self.chapter_dir / "3d" / out_name
        out_dir.mkdir(parents=True, exist_ok=True)

        print(f"[3D] 场景={scene.name} 引擎={spec.engine} 分辨率={spec.width}x{spec.height} 时长={camera.duration_sec:.1f}s")

        t0 = time.time()
        try:
            res = pv.render(scene, camera, spec, out_dir)
        except pbase.ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise pbase.ProviderError(
                f"3D 渲染失败：{exc!r}", provider=getattr(pv, "name", "?"))

        elapsed = time.time() - t0
        frames = res.data.get("frames", 0) if res.data else 0
        print(f"[3D] 完成 {frames} 帧 {elapsed:.1f} 秒 → {res.frames_dir or res.video}")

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

        pr = self._pick_ext("radio")
        out_dir = self.chapter_dir / "radio" / out_name
        out_dir.mkdir(parents=True, exist_ok=True)

        segs = len(script.segments)
        est = script.total_duration_estimate()
        print(f'[电台] 《{script.title or "未命名"}》{segs} 段，预估 {est:.1f} 秒')

        t0 = time.time()
        try:
            res = pr.render(script, out_dir)
        except pbase.ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise pbase.ProviderError(
                f"电台渲染失败：{exc!r}", provider=getattr(pr, "name", "?"))

        elapsed = time.time() - t0
        if res.audio:
            print(f"[电台] 完成 {res.duration:.1f} 秒 → {res.audio}")
            self.state.set_item("radio", state.ItemStatus.OK,
                                path=str(res.audio))
        else:
            print(f"[电台] 已导出清单（人工处理）→ {out_dir}")
            self.state.set_item("radio", state.ItemStatus.DEGRADED,
                                path=str(out_dir), note="等待人工处理")

        self._record("radio", getattr(pr, "name", "?"),
                     res.cost or Cost.zero(), elapsed=elapsed)
        self._spend("radio", shot_idx=None,
                    amount=float(getattr(res.cost, "yuan", 0) or 0))

        return res
