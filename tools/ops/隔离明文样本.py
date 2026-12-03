# -*- coding: utf-8 -*-
"""方案 A：明文样本移入隔离目录（先移不删），并写一份密码文档。

为什么这样做：
    加密包（SilverFox_样本_加密_20261204.zip）已经通过哈希验证，
    13/13 文件与原始明文逐字节一致 —— 也就是说包里的内容就是样本本身。
    既然如此，磁盘上再留 170 MB 明文样本只是风险：
      · 杀软可能把它当威胁隔离掉（证据就没了）
      · 手滑双击就可能再中一次
      · 备份盘 / 同步盘会把它带走

    所以把明文集中移到一个目录里（待删_明文样本），
    由使用者确认后再删 —— 不直接删是因为这些是证据，
    留一个人工确认的环节。

密码写进三个地方，防止「过几个月忘了密码，包等于废了」：
    1. 加密样本/怎么解开.txt         （原始说明，已有，这次补密码章节）
    2. 加密样本/密码.txt              （单独一份，最容易被找到）
    3. 完整证据报告.md 追加一节       （报告里长期留存）
"""
import hashlib
import json
import shutil
import sys
from datetime import datetime
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\deepseek文件区\_evidence")
HOLD = BASE / "待删_明文样本"
ENC = BASE / "加密样本"
ZIP_NAME = "SilverFox_样本_加密_20261204.zip"
PASSWORD = "infected"

# 需要清出去的明文所在目录（相对 _evidence）
SRC_DIRS = [
    "RdService",
    "RdService_木马",
    "厂商提交\\提交包\\样本",
    "厂商提交\\精简包\\样本",
]
# 只移这些类型（报告、脚本、截图都留着）
SAMPLE_EXT = {".exe", ".dll", ".dat"}
SAMPLE_NAMES = {"cfg.ini"}


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    zip_path = ENC / ZIP_NAME
    if not zip_path.exists():
        print("  ❌ 加密包不存在，先跑 加密病毒样本.py")
        return 1

    # 读清单，用来校验「移走的明文确实有加密副本」
    manifest = json.loads((ENC / "SHA256清单.json").read_text(encoding="utf-8"))
    print("  加密包清单: %d 个文件" % len(manifest))

    HOLD.mkdir(parents=True, exist_ok=True)
    moved, skipped, mismatch = [], [], []

    print()
    print("  === 移动明文样本 ===")
    for rel in SRC_DIRS:
        d = BASE / rel
        if not d.exists():
            print("    ⚠️ 目录不存在: %s" % rel)
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file():
                continue
            if f.suffix.lower() not in SAMPLE_EXT and f.name not in SAMPLE_NAMES:
                continue
            digest = sha256(f)
            # 必须在加密清单里找到同哈希的副本，才允许移走
            if digest not in {v["sha256"] for v in manifest.values()}:
                mismatch.append(str(f))
                print("    ❌ 无加密副本，保留: %s" % f.name)
                continue
            # 按原目录结构放进隔离区，避免同名覆盖
            dest_dir = HOLD / rel.replace("\\", "_")
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / f.name
            if dest.exists():
                dest.unlink()
            shutil.move(str(f), str(dest))
            moved.append("%s → %s" % (rel, f.name))
            print("    ✅ %-40s → 待删_明文样本\\%s\\" % (f.name, dest_dir.name))

    total_mb = sum((p.stat().st_size for p in HOLD.rglob("*") if p.is_file()),
                   0) / 1024 / 1024
    print()
    print("  移走 %d 个文件 / %.1f MB" % (len(moved), total_mb))
    if mismatch:
        print("  ⚠️ %d 个文件没有加密副本，没动: %s" % (len(mismatch), mismatch))

    # ---- 密码写进文档 ----
    print()
    print("  === 写密码文档 ===")

    # 1) 单独一份
    pw_file = ENC / "密码.txt"
    pw_file.write_text(
        "SilverFox 样本加密包 · 密码\n"
        "============================\n\n"
        "文件: %s\n"
        "密码: %s\n\n"
        "算法: AES-256（WinZip AES / WZ_AES）\n"
        "生成时间: %s\n\n"
        "怎么打开:\n"
        "  用 7-Zip / WinRAR / Bandizip 打开，输入上面的密码。\n"
        "  Windows 自带 zip 不支持密码，双击预览会提示无法打开，这是正常的。\n\n"
        "注意:\n"
        "  解压出来的就是活病毒样本，只在断网环境里操作，\n"
        "  不要双击任何 exe，用完立刻把解压的明文删掉。\n"
        % (ZIP_NAME, PASSWORD, datetime.now().strftime("%Y-%m-%d %H:%M")),
        encoding="utf-8")
    print("    ✅ %s" % pw_file.name)

    # 2) 补进「怎么解开.txt」顶部
    guide = ENC / "怎么解开.txt"
    old = guide.read_text(encoding="utf-8") if guide.exists() else ""
    block = (
        "SilverFox 样本加密包\n"
        "====================\n\n"
        "密码: %s        ←←← 就是这行\n\n"
        "（原说明见下方）\n\n"
        "------------------------------------------------------------\n\n"
    ) % PASSWORD
    if "密码: %s" % PASSWORD not in old.split("（原说明见下方）")[0]:
        guide.write_text(block + old, encoding="utf-8")
        print("    ✅ 怎么解开.txt 顶部补了密码")

    # 3) 证据报告里追加一节
    report = BASE / "完整证据报告.md"
    if report.exists():
        t = report.read_text(encoding="utf-8")
        marker = "## 样本加密存储"
        if marker not in t:
            section = (
                "\n---\n\n"
                "## 样本加密存储\n\n"
                "样本本体已加密保存，磁盘上不留明文可执行文件。\n\n"
                "| 项 | 内容 |\n|---|---|\n"
                "| 加密包 | `加密样本/%s`（%.1f MB） |\n"
                "| 算法 | AES-256（WinZip AES / WZ_AES） |\n"
                "| 密码 | `%s` |\n"
                "| 清单 | `加密样本/SHA256清单.json`（unsqueeze 也能核对） |\n"
                "| 明文 | 已移入 `待删_明文样本/`，确认后删除 |\n\n"
                "为什么加密：明文 `.exe/.dll` 在磁盘上随时可能被执行，"
                "也可能被安全软件当威胁隔离掉，证据就没了；"
                "加密后它只是一串密文，既不认也不可执行。\n\n"
                "验证记录：无密码读取被拒（WZ_AES）、"
                "带密码解密后 13/13 文件 SHA-256 与原始明文一致。\n"
                % (ZIP_NAME, zip_path.stat().st_size / 1024 / 1024, PASSWORD)
            )
            report.write_text(t.rstrip() + section, encoding="utf-8")
            print("    ✅ 完整证据报告.md 追加「样本加密存储」一节")
        else:
            print("    （证据报告里已有该节，未重复追加）")
    else:
        print("    ⚠️ 没找到 完整证据报告.md")

    return 0


if __name__ == "__main__":
    sys.exit(main())
