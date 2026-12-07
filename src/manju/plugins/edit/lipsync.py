# -*- coding: utf-8 -*-
r"""edit 插件：对口型（lip-sync）—— 给真人剧用。

为什么需要：
    真人 AI 剧里，画面是生成的人物，台词是 TTS 合成的声音。
    不做对口型，嘴是静止的 —— 观众一眼就看出是假的。
    漫剧（水墨/2D）以旁白叙事为主、少给正面特写，可以不做；
    真人剧必须做，所以这个插件按「真人剧需求」实现。

支持两种形态（用 LIPSYNC_PROVIDER 选）：

  A. local —— 本地 Wav2Lip（免费，适合有显卡的开发机）
     配置：
         LIPSYNC_PROVIDER=local
         WAV2LIP_DIR=D:\AI\Wav2Lip          # 仓库目录（含 inference.py）
         WAV2LIP_PYTHON=python              # 可选，默认用当前解释器
         WAV2LIP_CHECKPOINT=                # 可选，默认 <WAV2LIP_DIR>/checkpoints/wav2lip_gan.pth

  B. http —— 通用云端接口（HeyGen / 闪剪 / 腾讯智影 / 阿里 EMO 或自建代理）
     配置：
         LIPSYNC_PROVIDER=http
         LIPSYNC_ENDPOINT=https://your-api/lipsync   # POST multipart: video + audio
         LIPSYNC_API_KEY=...
         LIPSYNC_POLL_INTERVAL=5        # 秒
         LIPSYNC_TIMEOUT=900            # 秒，超时即放弃
     协议假定（大多数家都长这样，接新平台只需适配 _http_submit/_http_poll）：
         POST endpoint  (multipart: video, audio) → {"id": "..."} 或直接 {"video_url": ...}
         GET  endpoint/{id} → {"status": "processing|done|failed", "video_url": "..."}
         GET  video_url → 二进制

设计原则（和管线其他环节一致）：
    · 失败**不阻断交付**：对口型失败就交付原成片（日志说明原因），不能让整集卡住
    · 产物原子替换：先下到 .tmp 再 replace
    · 成本按分钟记账（LIPSYNC_PRICE_MIN）
"""
import base64
import json
import mimetypes
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from ..base import EditProvider, EditResult
from ..registry import register
from ... import config
from ...core import atomic
from ...core.cost import Cost, to_si

# 轮询用的状态词（不同平台叫法不同，统一归一化）
_DONE = {"done", "completed", "complete", "success", "succeeded", "finished"}
_FAIL = {"failed", "error", "canceled", "cancelled", "rejected"}


def _public_upload_allowed():
    """是否允许把素材挂到公网目录（默认不允许）。

    为什么默认关：静态目录可被扫描/枚举，而口型素材是成片和人声。
    推荐姿势是 OSS 私有桶 + 15 分钟签名 URL；公网目录只作为应急开关。
    """
    v = str(getattr(config, "LIPSYNC_ALLOW_PUBLIC_UPLOAD", "0") or "").strip().lower()
    return v in ("1", "true", "yes", "on")


@register("edit", "lipsync")
class LipSyncEdit(EditProvider):
    """先正常剪辑，再对成片做一遍口型对齐。

    未配置（没有 LIPSYNC_API_KEY 也没有 WAV2LIP_DIR）时 available() 为 False，
    管线会自动退回普通剪辑，不会报错。
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # 可灵只收公网 URL：临时把视频拷到公网目录，任务结束必须删掉
        self._published = []

    def available(self):
        provider = (getattr(config, "LIPSYNC_PROVIDER", "") or "").strip().lower()
        if provider == "local":
            return bool(getattr(config, "WAV2LIP_DIR", ""))
        if provider == "kling":
            # 可灵只收公网 URL；而把素材挂公网有暴露风险，所以必须显式开启上传开关
            return bool(getattr(config, "KLING_API_KEY", "")
                        and getattr(config, "LIPSYNC_PUBLIC_URL", "")
                        and _public_upload_allowed())
        if provider == "http":
            return bool(getattr(config, "LIPSYNC_API_KEY", "")
                        and getattr(config, "LIPSYNC_ENDPOINT", ""))
        # 没显式选 provider 但配了 key 时，按 http 处理（兼容旧配置）
        return bool(getattr(config, "LIPSYNC_API_KEY", "") and getattr(config, "LIPSYNC_ENDPOINT", ""))

    def cost_estimate(self):
        return to_si("1.0")

    def build(self, chapter_dir, shots, audio, bgm, srt):
        t0 = time.time()
        chapter_dir = Path(chapter_dir)

        # 1) 先用现有剪辑出一版带声音的成片
        from .auto_cut import RhythmCut
        base = RhythmCut(self.config)
        res = base.build(chapter_dir, shots, audio, bgm, srt)

        video = getattr(res, "video", None)
        if not video or not Path(video).exists():
            return res          # 没出片就不做口型

        audio_path = Path(audio) if audio else None
        if not audio_path or not audio_path.exists():
            print("[剪辑/口型] 没有音频轨，跳过对口型")
            return res

        # 2) 口型对齐 —— 失败就降级交付（不能让整集卡住）
        try:
            fixed = self._align(Path(video), audio_path, chapter_dir)
        except Exception as exc:  # noqa: BLE001
            print("[剪辑/口型] 对齐失败，交付原成片（口型不会动）：%s" % exc)
            return res
        finally:
            # 可灵那类「把视频临时挂到公网」的实现，无论成败都要清理
            self._cleanup_published()

        if not fixed or not Path(fixed).exists():
            print("[剪辑/口型] 没有产出文件，交付原成片")
            return res

        # 3) 用对齐后的视频原子替换成片
        atomic.atomic_copy(Path(fixed), Path(video))

        secs = 0.0
        try:
            from ...tts import probe_duration
            secs = probe_duration(video) or 0
        except Exception:  # noqa: BLE001
            pass
        price = float(getattr(config, "LIPSYNC_PRICE_MIN", 1.0) or 1.0)
        return EditResult(
            video=video, pack_dir=getattr(res, "pack_dir", None),
            cost=Cost(to_si("%.4f" % (price * secs / 60.0)), "unit_price",
                      {"seconds": secs, "price_per_min": price,
                       "provider": getattr(config, "LIPSYNC_PROVIDER", "http")}),
            elapsed=time.time() - t0)

    # ================================================================ 分发
    def _align(self, video_path, audio_path, chapter_dir):
        """把视频的人脸口型对齐到音频，返回对齐后的视频路径。"""
        provider = (getattr(config, "LIPSYNC_PROVIDER", "") or "").strip().lower()
        if not provider:
            provider = "http" if getattr(config, "LIPSYNC_API_KEY", "") else ""
        if provider == "local":
            return self._align_local(video_path, audio_path, chapter_dir)
        if provider == "kling":
            return self._align_kling(video_path, audio_path, chapter_dir)
        if provider == "http":
            return self._align_http(video_path, audio_path, chapter_dir)
        raise RuntimeError(
            "未配置对口型：设置 LIPSYNC_PROVIDER=local（本地 Wav2Lip）"
            "或 kling（可灵，需 KLING_API_KEY + LIPSYNC_PUBLIC_URL）"
            "或 http + LIPSYNC_ENDPOINT + LIPSYNC_API_KEY")

    # ================================================================ 可灵对口型
    def _align_kling(self, video_path, audio_path, chapter_dir):
        """可灵 lip-sync：识别人脸 → 建任务 → 轮询 → 下载 → 原子替换。

        官方接口（2026-12 核对 https://kling.ai/document-api/api/video/lip-sync）：
            POST /v1/videos/identify-face          video_url → session_id + face_data[].face_id
            POST /v1/videos/advanced-lip-sync      session_id + face_choose[] → task_id
            GET  /v1/videos/advanced-lip-sync/{id} → task_status / task_result.videos[].url

        两个硬限制（决定了实现方式）：
            · 视频只能传公网 URL（或可灵自己生成的 video_id）→ 我们临时托管到公网目录
            · 音频可以 Base64（≤5MB、2~60 秒）→ 小文件直接内联，省一次上传
            · 一次只能对一张脸（face_choose[0]）
        """
        key = (getattr(config, "KLING_API_KEY", "") or "").strip()
        if not key:
            raise RuntimeError("缺少 KLING_API_KEY")
        base = (getattr(config, "KLING_BASE_URL", "") or "").strip().rstrip("/") \
            or "https://api-beijing.klingai.com"

        video_url = self._publish_media(video_path)
        sound_file = self._kling_sound(audio_path)
        audio_ms = self._audio_duration_ms(audio_path)

        data = self._kling_call(base, key, "POST", "/v1/videos/identify-face",
                                {"video_url": video_url, "video_id": ""}).get("data") or {}
        faces = data.get("face_data") or []
        if not faces:
            raise RuntimeError("可灵没在视频里识别人脸（需要正脸、边长 ≥512px、2~60 秒）")
        session_id = data.get("session_id")
        face_id = faces[0].get("face_id")

        body = {
            "session_id": session_id,
            "face_choose": [{
                "face_id": face_id,
                "sound_file": sound_file,
                "sound_start_time": 0,
                "sound_end_time": int(audio_ms),
                "sound_insert_time": 0,
                "sound_volume": 1,
                "original_audio_volume": 0,     # 原声压掉，只留配音
            }],
            "external_task_id": "",
        }
        created = self._kling_call(base, key, "POST", "/v1/videos/advanced-lip-sync", body)
        task_id = (created.get("data") or {}).get("task_id")
        if not task_id:
            raise RuntimeError("可灵没有返回 task_id：%s" % json.dumps(created, ensure_ascii=False)[:200])

        interval = float(getattr(config, "LIPSYNC_POLL_INTERVAL", 5) or 5)
        timeout = float(getattr(config, "LIPSYNC_TIMEOUT", 900) or 900)
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(interval)
            info = self._kling_call(base, key, "GET",
                                    "/v1/videos/advanced-lip-sync/%s" % task_id)
            d = info.get("data") or {}
            status = str(d.get("task_status", "")).lower()
            if status in ("succeed", "succeeded", "success"):
                videos = (d.get("task_result") or {}).get("videos") or []
                if not videos:
                    raise RuntimeError("可灵任务成功但没有视频结果")
                return self._http_download(videos[0].get("url"), chapter_dir, "")
            if status in ("failed",):
                raise RuntimeError("可灵对口型失败：%s" % (d.get("task_status_msg") or ""))
        raise RuntimeError("可灵对口型超时（>%d 秒）" % timeout)

    @staticmethod
    def _kling_call(base, key, method, path, payload=None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(base + path, data=data, method=method, headers={
            "Authorization": "Bearer %s" % key,
            "Content-Type": "application/json",
            "User-Agent": "manju-lipsync/1.0",
        })
        try:
            raw = urllib.request.urlopen(req, timeout=120).read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError("可灵 HTTP %s %s：%s"
                               % (exc.code, path, exc.read()[:300].decode("utf-8", "replace")))
        return json.loads(raw)

    def _publish_media(self, video_path):
        """把视频拷到「被 nginx 暴露的公网目录」，返回可被可灵拉取的 URL。

        为什么必须这样：可灵没有文件上传接口，只接受公网 URL 或它自己的 video_id。
        所以用自己服务器临时挂出去，任务结束由 _cleanup_published() 删掉。
        """
        if not _public_upload_allowed():
            raise RuntimeError(
                "把素材挂到公网目录有暴露风险，默认关闭（LIPSYNC_ALLOW_PUBLIC_UPLOAD=0）。\n"
                "推荐改用 OSS 私有桶 + 短时效签名 URL；确有需要再显式设 "
                "LIPSYNC_ALLOW_PUBLIC_UPLOAD=1，并确保该目录不在公网可枚举。")
        pub_dir = (getattr(config, "LIPSYNC_PUBLIC_DIR", "") or "").strip()
        pub_url = (getattr(config, "LIPSYNC_PUBLIC_URL", "") or "").strip().rstrip("/")
        if not pub_dir or not pub_url:
            raise RuntimeError(
                "可灵只接受公网视频 URL。请在 .env 配 LIPSYNC_PUBLIC_DIR（本地目录）"
                "与 LIPSYNC_PUBLIC_URL（nginx 对应的公网前缀）；"
                "不想暴露服务器就改用 LIPSYNC_PROVIDER=local（Wav2Lip，纯本地）")
        d = Path(pub_dir)
        d.mkdir(parents=True, exist_ok=True)
        name = "%s_%s" % (uuid.uuid4().hex[:12], Path(video_path).name)
        target = d / name
        shutil.copyfile(Path(video_path), target)
        self._published.append(target)
        return "%s/%s" % (pub_url, name)

    def _kling_sound(self, audio_path):
        """音频优先 Base64（≤4MB 原始大小，留足余量）；超了走公网目录。"""
        data = Path(audio_path).read_bytes()
        if len(data) <= 4 * 1024 * 1024:
            return "data:audio/mpeg;base64," + base64.b64encode(data).decode()
        return self._publish_media(audio_path)

    @staticmethod
    def _audio_duration_ms(audio_path):
        """可灵要毫秒级的音频起止（且裁剪后不得短于 2 秒）。"""
        try:
            from ...tts import probe_duration
            secs = float(probe_duration(audio_path) or 0)
        except Exception:  # noqa: BLE001
            secs = 0
        return max(2000, int(secs * 1000))

    def _cleanup_published(self):
        for p in self._published:
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
        self._published.clear()

    # ================================================================ 本地 Wav2Lip
    def _align_local(self, video_path, audio_path, chapter_dir):
        wav2lip_dir = Path(getattr(config, "WAV2LIP_DIR", "") or "")
        if not wav2lip_dir.is_dir():
            raise RuntimeError("WAV2LIP_DIR 不存在：%s" % wav2lip_dir)
        inference = wav2lip_dir / "inference.py"
        if not inference.exists():
            raise RuntimeError("找不到 %s（Wav2Lip 仓库不完整）" % inference)

        checkpoint = Path(getattr(config, "WAV2LIP_CHECKPOINT", "") or
                          (wav2lip_dir / "checkpoints" / "wav2lip_gan.pth"))
        if not checkpoint.exists():
            raise RuntimeError(
                "找不到 Wav2Lip 权重 %s\n"
                "下载：https://github.com/Rudrabha/Wav2Lip/releases （wav2lip_gan.pth）" % checkpoint)

        python = getattr(config, "WAV2LIP_PYTHON", "") or sys.executable
        out = Path(chapter_dir) / "lipsync.mp4"
        tmp = out.with_suffix(".tmp.mp4")

        cmd = [python, "inference.py",
               "--checkpoint_path", str(checkpoint),
               "--face", str(video_path),
               "--audio", str(audio_path),
               "--outfile", str(tmp)]
        # Wav2Lip 在 6GB 显存上必须小 batch 才不 OOM（实测 batch 4 / 分辨率 480 稳）
        extra = getattr(config, "WAV2LIP_EXTRA_ARGS", "")
        if extra:
            cmd += str(extra).split()

        proc = subprocess.run(cmd, cwd=str(wav2lip_dir), capture_output=True)
        if proc.returncode != 0:
            tail = (proc.stderr or b"").decode("utf-8", "replace")[-400:]
            raise RuntimeError("Wav2Lip 执行失败（exit %d）：%s" % (proc.returncode, tail))
        if not tmp.exists():
            raise RuntimeError("Wav2Lip 没有产出 %s" % tmp)
        tmp.replace(out)
        return out

    # ================================================================ 通用 HTTP
    def _align_http(self, video_path, audio_path, chapter_dir):
        endpoint = (getattr(config, "LIPSYNC_ENDPOINT", "") or "").rstrip("/")
        key = getattr(config, "LIPSYNC_API_KEY", "")
        if not endpoint:
            raise RuntimeError("缺少 LIPSYNC_ENDPOINT")

        task = self._http_submit(endpoint, key, video_path, audio_path)
        if task.get("video_url"):                     # 有的平台同步返回
            return self._http_download(task["video_url"], chapter_dir, key)

        tid = task.get("id") or task.get("task_id") or task.get("request_id")
        if not tid:
            raise RuntimeError("接口没有返回任务 id：%s" % json.dumps(task, ensure_ascii=False)[:200])

        interval = float(getattr(config, "LIPSYNC_POLL_INTERVAL", 5) or 5)
        timeout = float(getattr(config, "LIPSYNC_TIMEOUT", 900) or 900)
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(interval)
            info = self._http_poll(endpoint, key, tid)
            status = str(info.get("status", "")).strip().lower()
            if status in _DONE:
                url = info.get("video_url") or info.get("url") or info.get("result")
                if not url:
                    raise RuntimeError("任务完成但没有返回视频地址：%s"
                                       % json.dumps(info, ensure_ascii=False)[:200])
                return self._http_download(url, chapter_dir, key)
            if status in _FAIL:
                raise RuntimeError("对口型任务失败：%s"
                                   % json.dumps(info, ensure_ascii=False)[:200])
        raise RuntimeError("对口型超时（>%d 秒）" % timeout)

    def _http_submit(self, endpoint, key, video_path, audio_path):
        """multipart 上传：video + audio。"""
        boundary = "----manju" + uuid.uuid4().hex
        parts = []
        for field, p in (("video", Path(video_path)), ("audio", Path(audio_path))):
            ctype = mimetypes.guess_type(str(p))[0] or "application/octet-stream"
            parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"; "
                          "filename=\"%s\"\r\nContent-Type: %s\r\n\r\n"
                          % (boundary, field, p.name, ctype)).encode("utf-8"))
            parts.append(Path(p).read_bytes())
            parts.append(b"\r\n")
        parts.append(("--%s--\r\n" % boundary).encode("utf-8"))
        body = b"".join(parts)

        req = urllib.request.Request(endpoint, data=body, method="POST", headers={
            "Content-Type": "multipart/form-data; boundary=%s" % boundary,
            "Authorization": "Bearer %s" % key,
            "User-Agent": "manju-lipsync/1.0",
        })
        try:
            raw = urllib.request.urlopen(req, timeout=120).read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError("上传失败 HTTP %s：%s"
                               % (exc.code, exc.read()[:300].decode("utf-8", "replace")))
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("上传失败：%s" % exc)
        return json.loads(raw)

    def _http_poll(self, endpoint, key, task_id):
        req = urllib.request.Request("%s/%s" % (endpoint, task_id), headers={
            "Authorization": "Bearer %s" % key, "User-Agent": "manju-lipsync/1.0"})
        raw = urllib.request.urlopen(req, timeout=60).read()
        return json.loads(raw)

    def _http_download(self, url, chapter_dir, key):
        out = Path(chapter_dir) / "lipsync.mp4"
        tmp = out.with_suffix(".tmp.mp4")
        req = urllib.request.Request(url, headers={
            "Authorization": "Bearer %s" % key, "User-Agent": "manju-lipsync/1.0"})
        with urllib.request.urlopen(req, timeout=300) as resp, open(tmp, "wb") as fh:
            shutil.copyfileobj(resp, fh)
        if not tmp.exists() or tmp.stat().st_size == 0:
            raise RuntimeError("下载到的视频为空")
        tmp.replace(out)
        return out
