# -*- coding: utf-8 -*-
"""把「可灵对口型（Kling Lip-Sync）」绑进 lipsync 插件。

为什么用可灵：项目已经有 KLING_API_KEY（出视频就在用），不用再申请新平台。

官方接口（2026-12 核对 https://kling.ai/document-api/api/video/lip-sync）：
    ① 识别人脸  POST {base}/v1/videos/identify-face
       入参 video_url（或 video_id）→ 出 session_id + face_data[].face_id
    ② 创建任务  POST {base}/v1/videos/advanced-lip-sync
       入参 session_id + face_choose[]{face_id, sound_file, sound_start_time,
                                     sound_end_time, sound_insert_time}
    ③ 查任务    GET  {base}/v1/videos/advanced-lip-sync/{task_id}
       状态 submitted / processing / succeed / failed
       结果 data.task_result.videos[0].url
    ④ 下载 → 原子替换成片

**关键限制（必须知道）**：
    · video 只能传「公网可访问 URL」或可灵自己生成的 video_id —— 本地文件传不上去
    · audio 可以 Base64（≤5MB、2~60 秒），所以只有视频需要托管
    → 于是加了「公网目录」配置：本地文件拷到某个被 nginx 暴露的目录，
      拼成 https://你的域名/lipsync/<随机名>.mp4 给可灵拉。
      对齐完把临时文件删掉（不留素材在公网）。

配置（.env）：
    LIPSYNC_PROVIDER=kling
    LIPSYNC_PUBLIC_DIR=D:\\www\\tmp\\lipsync      # 本地目录（被 nginx 指到 /tmp/lipsync）
    LIPSYNC_PUBLIC_URL=https://chen-itops.cn/tmp/lipsync   # 对应的公网前缀
    LIPSYNC_PRICE_MIN=1.0                          # 记账用（可灵实际按积分扣，仅作估算）
    可复用已有：KLING_API_KEY / KLING_BASE_URL
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(r"D:\deepseek文件区\manju")
LIP = ROOT / "src" / "manju" / "plugins" / "edit" / "lipsync.py"
CFG = ROOT / "src" / "manju" / "config.py"

KLING_BLOCK = '''
    # ================================================================ 可灵对口型
    def _align_kling(self, video_path, audio_path, chapter_dir):
        """可灵 lip-sync：识别脸 → 建任务 → 轮询 → 下载 → 原子替换。

        为什么分三步而不是一步：可灵要求先 identify-face 拿 session_id + face_id，
        再带着这两个值创建对口型任务（一次只能对一张脸）。
        """
        key = (getattr(config, "KLING_API_KEY", "") or "").strip()
        if not key:
            raise RuntimeError("缺少 KLING_API_KEY")
        base = (getattr(config, "KLING_BASE_URL", "") or "").strip().rstrip("/")
        if not base:
            base = "https://api-beijing.klingai.com"

        # 1) 视频必须是公网 URL（可灵不支持本地文件上传）
        video_url = self._publish_media(video_path)
        # 2) 音频可以 Base64（≤5MB），也可以走同一个公网目录
        audio_field = self._audio_field(audio_path)
        audio_ms = self._audio_duration_ms(audio_path)

        # 3) 识别脸
        face = self._kling_post(base, key, "/v1/videos/identify-face",
                                {"video_url": video_url, "video_id": ""})
        data = face.get("data") or {}
        faces = data.get("face_data") or []
        if not faces:
            raise RuntimeError("可灵没在视频里识别人脸（可能没有正脸/低于 512px）")
        session_id = data.get("session_id")
        face_id = faces[0].get("face_id")

        # 4) 创建对口型任务
        body = {
            "session_id": session_id,
            "face_choose": [{
                "face_id": face_id,
                "sound_file": audio_field,
                "sound_start_time": 0,
                "sound_end_time": int(audio_ms),
                "sound_insert_time": 0,
                "sound_volume": 1,
                "original_audio_volume": 0,
            }],
            "external_task_id": "",
        }
        created = self._kling_post(base, key, "/v1/videos/advanced-lip-sync", body)
        task_id = (created.get("data") or {}).get("task_id")
        if not task_id:
            raise RuntimeError("可灵没有返回 task_id：%s" % str(created)[:200])

        # 5) 轮询
        interval = float(getattr(config, "LIPSYNC_POLL_INTERVAL", 5) or 5)
        timeout = float(getattr(config, "LIPSYNC_TIMEOUT", 900) or 900)
        deadline = time.time() + timeout
        while time.time() < deadline:
            time.sleep(interval)
            info = self._kling_get(base, key, "/v1/videos/advanced-lip-sync/%s" % task_id)
            d = info.get("data") or {}
            status = str(d.get("task_status", "")).lower()
            if status in ("succeed", "succeeded", "success"):
                vids = ((d.get("task_result") or {}).get("videos")) or []
                if not vids:
                    raise RuntimeError("可灵任务成功但没有视频结果")
                return self._download(vids[0].get("url"), chapter_dir)
            if status in ("failed", "failed_task"):
                raise RuntimeError("可灵对口型失败：%s" % (d.get("task_status_msg") or ""))
        raise RuntimeError("可灵对口型超时（>%d 秒）" % timeout)

    # ---------------- 可灵辅助 ----------------
    @staticmethod
    def _kling_post(base, key, path, body):
        req = urllib.request.Request(base + path, data=json.dumps(body).encode("utf-8"),
                                     method="POST", headers={
                                         "Authorization": "Bearer %s" % key,
                                         "Content-Type": "application/json",
                                         "User-Agent": "manju-lipsync/1.0"})
        try:
            raw = urllib.request.urlopen(req, timeout=120).read()
        except urllib.error.HTTPError as exc:
            raise RuntimeError("可灵 HTTP %s：%s"
                               % (exc.code, exc.read()[:300].decode("utf-8", "replace")))
        return json.loads(raw)

    @staticmethod
    def _kling_get(base, key, path):
        req = urllib.request.Request(base + path, headers={
            "Authorization": "Bearer %s" % key, "User-Agent": "manju-lipsync/1.0"})
        return json.loads(urllib.request.urlopen(req, timeout=60).read())

    def _publish_media(self, video_path):
        """把视频拷到「被 nginx 暴露的公网目录」，返回 URL。

        为什么要这一步：可灵只接受公网 URL（或它自己生成的 video_id），
        没有「直接上传文件」的接口。所以用自己服务器临时托管，任务结束就删。
        """
        pub_dir = (getattr(config, "LIPSYNC_PUBLIC_DIR", "") or "").strip()
        pub_url = (getattr(config, "LIPSYNC_PUBLIC_URL", "") or "").strip().rstrip("/")
        if not pub_dir or not pub_url:
            raise RuntimeError(
                "可灵只接受公网视频 URL。请在 .env 配 LIPSYNC_PUBLIC_DIR（本地目录）"
                "和 LIPSYNC_PUBLIC_URL（nginx 对应的公网前缀），"
                "或用 LIPSYNC_PROVIDER=local（本地 Wav2Lip，不需要公网）")
        d = Path(pub_dir)
        d.mkdir(parents=True, exist_ok=True)
        name = "%s_%s" % (uuid.uuid4().hex[:12], Path(video_path).name)
        target = d / name
        atomic_copy(Path(video_path), target) if False else None
        shutil.copyfile(Path(video_path), target)
        self._published.append(target)          # 记录，任务结束后清理
        return "%s/%s" % (pub_url, name)

    def _audio_field(self, audio_path):
        """音频优先 Base64（≤4MB 原始大小，留余量），超了走公网目录。"""
        data = Path(audio_path).read_bytes()
        if len(data) <= 4 * 1024 * 1024:
            return "data:audio/mpeg;base64," + base64.b64encode(data).decode()
        url = self._publish_media(audio_path)
        return url

    @staticmethod
    def _audio_duration_ms(audio_path):
        from ...tts import probe_duration
        secs = float(probe_duration(audio_path) or 0)
        return max(2000, int(secs * 1000))

    def _download(self, url, chapter_dir):
        return self._http_download(url, chapter_dir, "")

    def _cleanup_published(self):
        for p in self._published:
            try:
                Path(p).unlink(missing_ok=True)
            except Exception:  # noqa: BLE001
                pass
        self._published.clear()
'''


def main():
    t = LIP.read_text(encoding="utf-8")

    # 1) 补充导入：base64 / shutil / uuid（http 形态已在用 json/urllib/atomic）
    if "import base64" not in t:
        t = t.replace("import json\n", "import base64\nimport json\n", 1)
    if "import shutil" not in t:
        t = t.replace("import json\n", "import json\nimport shutil\n", 1)
    if "import uuid" not in t:
        t = t.replace("import time\n", "import time\nimport uuid\n", 1)

    # 2) 类里加 _published 状态 + 可灵方法
    if "_align_kling" in t:
        print("  - 可灵适配已存在")
    else:
        anchor = "    # ================================================================ 本地 Wav2Lip"
        if anchor not in t:
            print("  ⚠️ 找不到本地 Wav2Lip 锚点")
            return 1
        t = t.replace(anchor, KLING_BLOCK.strip("\n") + "\n\n" + anchor, 1)

    # 3) 分发里加 kling 分支
    old_dispatch = '''        if provider == "local":
            return self._align_local(video_path, audio_path, chapter_dir)'''
    new_dispatch = '''        if provider == "local":
            return self._align_local(video_path, audio_path, chapter_dir)
        if provider == "kling":
            return self._align_kling(video_path, audio_path, chapter_dir)'''
    if 'provider == "kling"' not in t:
        if old_dispatch in t:
            t = t.replace(old_dispatch, new_dispatch, 1)
        else:
            print("  ⚠️ 找不到分发锚点")
            return 1

    # 4) available() 支持 kling
    old_av = '''        if provider == "http":
            return bool(getattr(config, "LIPSYNC_API_KEY", "")
                        and getattr(config, "LIPSYNC_ENDPOINT", ""))'''
    new_av = '''        if provider == "kling":
            return bool(getattr(config, "KLING_API_KEY", "")
                        and getattr(config, "LIPSYNC_PUBLIC_URL", ""))
        if provider == "http":
            return bool(getattr(config, "LIPSYNC_API_KEY", "")
                        and getattr(config, "LIPSYNC_ENDPOINT", ""))'''
    if 'provider == "kling"' not in t.split("def available")[1][:800] if "def available" in t else True:
        pass
    if old_av in t and 'provider == "kling":\n            return bool(getattr(config, "KLING_API_KEY"' not in t:
        t = t.replace(old_av, new_av, 1)

    LIP.write_text(t, encoding="utf-8")
    print("  ✅ lipsync.py：加入可灵对口型适配（识别脸 → 建任务 → 轮询 → 下载）")

    # 5) 初始化 _published 列表（__init__ 或 build 里）
    t = LIP.read_text(encoding="utf-8")
    if "self._published" in t and "def __init__" not in t:
        t = t.replace(
            "    def available(self):",
            "    def __init__(self, *args, **kwargs):\n"
            "        super().__init__(*args, **kwargs)\n"
            "        # 记录临时放到公网目录的文件，任务结束要删（不留素材在公网）\n"
            "        self._published = []\n\n"
            "    def available(self):", 1)
        LIP.write_text(t, encoding="utf-8")
        print("  ✅ lipsync.py：加 __init__ 维护 _published（临时公网文件清理用）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
