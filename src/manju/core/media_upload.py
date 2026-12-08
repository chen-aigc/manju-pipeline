# -*- coding: utf-8 -*-
"""把本地素材变成「外部服务能拉取的 URL」—— OSS 私有桶签名 URL / 公网目录。

为什么需要这一层：
    可灵这类对口型接口只收公网 URL（没有文件上传接口）。
    最省事的做法是开一个 nginx 目录，但**静态目录可被扫描/枚举**，素材是成片和人声，
    这个暴露面不该常开。业界标准做法是对象存储私有桶 + 短时效签名 URL。

两种实现，按 `LIPSYNC_UPLOAD_MODE` 选（留空则自动判断）：
    oss         阿里云 OSS 私有桶：上传 → sign_url(expires=15min) → 任务结束删对象
                对象默认私有，URL 过期即失效，**没有可枚举的目录**
    public_dir  本地目录 + nginx 暴露（应急开关，需 LIPSYNC_ALLOW_PUBLIC_UPLOAD=1）

依赖：
    oss          pip install oss2（约 3 MB）
    public_dir   无

配置（.env）：
    LIPSYNC_UPLOAD_MODE=oss                  # 建议显式写 oss
    LIPSYNC_OSS_ENDPOINT=oss-cn-hangzhou.aliyuncs.com
    LIPSYNC_OSS_BUCKET=your-bucket
    LIPSYNC_OSS_ACCESS_KEY_ID=...            # 建议只授权该 bucket 读写
    LIPSYNC_OSS_ACCESS_KEY_SECRET=...
    LIPSYNC_OSS_PREFIX=manju-lipsync/        # 对象前缀（方便定期清理）
    LIPSYNC_OSS_EXPIRES=900                  # 签名有效期（秒）
"""
import sys
from pathlib import Path

from .. import config

if sys.stdout is not None:  # 被 Web 进程导入时 sys.stdout 可能为 None
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:  # noqa: BLE001
        pass


# 公网目录模式下要清理的本地文件（模块级，进程内有效）
_PUBLIC_FILES = []


def _val(name, default=""):
    return str(getattr(config, name, default) or "").strip()


def _oss_configured():
    need = ("LIPSYNC_OSS_ENDPOINT", "LIPSYNC_OSS_BUCKET",
            "LIPSYNC_OSS_ACCESS_KEY_ID", "LIPSYNC_OSS_ACCESS_KEY_SECRET")
    return all(_val(k) for k in need)


def mode():
    """当前上传模式：oss / public_dir / ""（不可用）。"""
    explicit = _val("LIPSYNC_UPLOAD_MODE").lower()
    if explicit in ("oss", "public_dir"):
        return explicit
    if _oss_configured():
        return "oss"
    if _val("LIPSYNC_ALLOW_PUBLIC_UPLOAD").lower() in ("1", "true", "yes", "on") \
            and _val("LIPSYNC_PUBLIC_DIR") and _val("LIPSYNC_PUBLIC_URL"):
        return "public_dir"
    return ""


def available():
    return mode() != ""


def describe():
    """给报错信息用的一句话说明当前为什么不可用。"""
    m = mode()
    if m == "oss":
        return "OSS 私有桶签名 URL（推荐）"
    if m == "public_dir":
        return "公网目录（应急模式，存在暴露风险）"
    return ("未配置素材托管：推荐 LIPSYNC_UPLOAD_MODE=oss + LIPSYNC_OSS_*；"
            "或应急开 LIPSYNC_ALLOW_PUBLIC_UPLOAD=1 + LIPSYNC_PUBLIC_DIR/URL")


def publish(local_path, prefix_hint=""):
    """上传一个文件，返回可被外部拉取的 URL。

    返回的是**临时** URL：任务结束要调 cleanup()，否则 OSS 里会留垃圾对象。
    """
    m = mode()
    if m == "oss":
        return _publish_oss(str(local_path), prefix_hint)
    if m == "public_dir":
        return _publish_public_dir(str(local_path))
    raise RuntimeError("素材托管不可用：" + describe())


# ------------------------------------------------------------------ OSS
def _oss_bucket():
    import oss2  # 延迟导入：不装 oss2 时其它形态照常工作

    auth = oss2.Auth(_val("LIPSYNC_OSS_ACCESS_KEY_ID"),
                     _val("LIPSYNC_OSS_ACCESS_KEY_SECRET"))
    return oss2, oss2.Bucket(auth, _val("LIPSYNC_OSS_ENDPOINT"), _val("LIPSYNC_OSS_BUCKET"))


def _publish_oss(local_path, prefix_hint="") -> str:
    import uuid

    oss2, bucket = _oss_bucket()
    prefix = _val("LIPSYNC_OSS_PREFIX", "manju-lipsync/").lstrip("/")
    if prefix and not prefix.endswith("/"):
        prefix += "/"
    hint = (prefix_hint or Path(local_path).stem).replace("/", "_")[:40]
    key = "%s%s_%s%s" % (prefix, hint, uuid.uuid4().hex[:12], Path(local_path).suffix)
    bucket.put_object_from_file(key, local_path)

    expires = int(_val("LIPSYNC_OSS_EXPIRES", "900") or 900)
    url = bucket.sign_url("GET", key, expires)
    # 记录以便任务结束后删除（OSS 里不能留长期对象）
    _PUBLIC_FILES.append(("oss", key))
    return url


# ------------------------------------------------------------- 公网目录
def _publish_public_dir(local_path) -> str:
    import shutil
    import uuid

    if _val("LIPSYNC_ALLOW_PUBLIC_UPLOAD").lower() not in ("1", "true", "yes", "on"):
        raise RuntimeError(
            "公网目录模式需要显式开启 LIPSYNC_ALLOW_PUBLIC_UPLOAD=1。"
            "推荐改用 OSS 私有桶签名 URL（LIPSYNC_UPLOAD_MODE=oss）。")

    pub_dir = Path(_val("LIPSYNC_PUBLIC_DIR"))
    pub_url = _val("LIPSYNC_PUBLIC_URL").rstrip("/")
    if not pub_dir or not pub_url:
        raise RuntimeError("缺少 LIPSYNC_PUBLIC_DIR / LIPSYNC_PUBLIC_URL")

    pub_dir.mkdir(parents=True, exist_ok=True)
    name = "%s_%s" % (uuid.uuid4().hex[:12], Path(local_path).name)
    target = pub_dir / name
    shutil.copyfile(local_path, target)
    _PUBLIC_FILES.append(("file", str(target)))
    return "%s/%s" % (pub_url, name)


# ---------------------------------------------------------------- 清理
def cleanup():
    """删除本次上传的临时对象/文件（失败只打印，不抛）。"""
    items = list(_PUBLIC_FILES)
    _PUBLIC_FILES.clear()
    for kind, ref in items:
        try:
            if kind == "file":
                Path(ref).unlink(missing_ok=True)
            elif kind == "oss":
                _, bucket = _oss_bucket()
                bucket.delete_object(ref)
        except Exception as exc:  # noqa: BLE001
            print("[素材托管] 清理失败（%s %s）：%s" % (kind, ref, exc))


def pending():
    """当前待清理项（测试/排查用）。"""
    return list(_PUBLIC_FILES)
