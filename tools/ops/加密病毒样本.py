# -*- coding: utf-8 -*-
"""把病毒样本本体加密成 AES-256 受密码保护的 zip。

为什么加密（而不是直接放着）：
    1. 明文 .exe/.dll 在磁盘上随时可能被执行（双击、被别的程序加载）
    2. 杀软随时可能把样本当威胁隔离掉，证据就没了
    3. 明文样本无法安全地放在备份盘/云盘/发给别人

加密方式：
    pyzipper（AES-256，WinZip AES 标准）
    → 7-Zip / WinRAR / Bandizip 都能直接打开
    → Windows 自带的 zip 不支持密码，所以没用 Compress-Archive

密码约定：
    infected （恶意样本分析行业的通用约定）
    解压后请立刻重新隔离，不要在联网环境里解开。

做法：
    1. 收集唯一的样本文件（RdService_木马 那套是全的，含 service_info.json）
    2. 建 AES zip，记录每个文件的 SHA-256
    3. 解压回内存逐字节比对（验证加密包没坏、内容一致）
    4. 输出哈希清单到 zip 外面，方便不解压也能核对
"""
import hashlib
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

import pyzipper

BASE = Path(r"D:\deepseek文件区\_evidence")
SRC_DIRS = [
    BASE / "RdService_木马",      # 最全：含 service_info.json / Rd_Service.reg
    BASE / "RdService",
]
OUT_DIR = BASE / "加密样本"
ZIP_NAME = "SilverFox_样本_加密_20261204.zip"
PASSWORD = b"infected"

# 这些是样本本体 + 需要一起封存的证据小文件
KEEP = {
    "dmservice.exe", "diskmgr.exe", "rdcodec.dll",
    "avcodec-61.dll", "avutil-59.dll", "swresample-5.dll", "swscale-8.dll",
    "cfg.ini", "host.dat", "Rd_Service.reg", "service_info.json",
    "文件哈希清单.txt", "连接记录.txt",
}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def collect():
    """按优先级收集：先 RdService_木马，再 RdService 补缺。"""
    got = {}   # 文件名 → 源路径
    for d in SRC_DIRS:
        if not d.exists():
            continue
        for f in d.iterdir():
            if f.is_file() and f.name in KEEP and f.name not in got:
                got[f.name] = f
    return got


def main():
    files = collect()
    if not files:
        print("  ❌ 没找到样本文件")
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = OUT_DIR / ZIP_NAME
    if zip_path.exists():
        zip_path.unlink()

    manifest = {}
    print("  === 待加密文件 ===")
    for name, p in sorted(files.items()):
        digest = sha256(p)
        manifest[name] = {"size": p.stat().st_size, "sha256": digest}
        print("    %-22s %9d 字节  %s" % (name, p.stat().st_size, digest[:16]))

    # ---- 写加密 zip ----
    with pyzipper.AESZipFile(
            zip_path, "w",
            compression=pyzipper.ZIP_DEFLATED,
            encryption=pyzipper.WZ_AES) as zf:
        zf.setpassword(PASSWORD)
        zf.setencryption(pyzipper.WZ_AES, nbits=256)
        for name, p in sorted(files.items()):
            zf.write(p, arcname=name)
        # 哈希清单也一起放进去
        zf.writestr("SHA256清单.json",
                    json.dumps(manifest, ensure_ascii=False, indent=2))

    size_mb = zip_path.stat().st_size / 1024 / 1024
    print()
    print("  ✅ 已生成: %s  (%.1f MB)" % (zip_path.name, size_mb))

    # ---- 验证 1：无密码打不开 ----
    try:
        with pyzipper.AESZipFile(zip_path) as zf:
            names = zf.namelist()
            zf.read(names[0])
        print("  ❌ 错误：不提供密码也能读出内容！")
    except RuntimeError as e:
        print("  ✅ 无密码读取被拒: %s" % str(e)[:60])

    # ---- 验证 2：带密码能读，且哈希一致 ----
    ok = 0
    bad = []
    with pyzipper.AESZipFile(zip_path) as zf:
        zf.setpassword(PASSWORD)
        for name, meta in manifest.items():
            data = zf.read(name)
            h = hashlib.sha256(data).hexdigest()
            if h == meta["sha256"] and len(data) == meta["size"]:
                ok += 1
            else:
                bad.append(name)
    print("  ✅ 带密码解密并比对哈希: %d/%d 一致%s"
          % (ok, len(manifest), "" if not bad else "  ❌ 不一致: %s" % bad))

    # ---- 把清单写到 zip 外面（不解压也能核对）----
    list_path = OUT_DIR / "SHA256清单.json"
    list_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2),
                         encoding="utf-8")
    print("  ✅ 哈希清单: %s" % list_path.name)

    # ---- 解压说明 ----
    readme = OUT_DIR / "怎么解开.txt"
    readme.write_text(
        "SilverFox 样本加密包\n"
        "====================\n\n"
        "密码: infected\n\n"
        "为什么加密：\n"
        "  明文 .exe/.dll 在磁盘上随时可能被执行，也可能被杀软当威胁清掉。\n"
        "  加密后它只是一串密文，杀软不认、也双击不了。\n\n"
        "怎么打开：\n"
        "  7-Zip / WinRAR / Bandizip 都支持 AES-256 加密 zip，直接输入密码即可。\n"
        "  不要用 Windows 双击预览（自带 zip 不支持密码）。\n\n"
        "重要：\n"
        "  1. 只在断网/隔离环境里解压\n"
        "  2. 解压后不要双击任何 exe\n"
        "  3. 用完把解压出来的明文删掉，别留在磁盘上\n"
        "  4. 解压前后可用 SHA256清单.json 校验一致性\n\n"
        "文件含义：\n"
        "  dmservice.exe    服务宿主与主控（键盘钩子/剪贴板/进程守护）\n"
        "  diskmgr.exe      加壳的 WebRTC 远程桌面客户端（21.8MB，熵 8.00）\n"
        "  rdcodec.dll      libvpx 视频编解码器\n"
        "  avcodec/avutil/swresample/swscale-*.dll   FFmpeg 组件（被远控复用）\n"
        "  cfg.ini          加密配置（内含 C2 地址，静态分析看不到明文）\n"
        "  host.dat         加密配置数据\n"
        "  Rd_Service.reg   服务注册表导出\n"
        "  service_info.json  服务配置信息\n",
        encoding="utf-8")
    print("  ✅ 说明: %s" % readme.name)

    return 0


if __name__ == "__main__":
    sys.exit(main())
