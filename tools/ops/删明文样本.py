# -*- coding: utf-8 -*-
"""收尾：校验隔离区每个文件都有加密副本，然后删除明文，最后复查。

为什么先校验再删：
    删了就没法回退。虽然加密包已经过 13/13 哈希校验，
    但删除前再对隔离区里每个文件算一次 SHA-256，
    确认「这个文件在加密包的清单里」——确认不了的一律保留。
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

BASE = Path(r"D:\deepseek文件区\_evidence")
HOLD = BASE / "待删_明文样本"
ENC = BASE / "加密样本"
MANIFEST = ENC / "SHA256清单.json"


def sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    if not MANIFEST.exists():
        print("  ❌ 找不到加密清单")
        return 1
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    known = {v["sha256"] for v in manifest.values()}
    print("  加密包清单: %d 个唯一文件" % len(known))

    if not HOLD.exists():
        print("  隔离区不存在，可能已删过")
        return 0

    files = [p for p in HOLD.rglob("*") if p.is_file()]
    print("  隔离区: %d 个文件" % len(files))

    verified, unsafe = [], []
    for p in files:
        d = sha256(p)
        (verified if d in known else unsafe).append((p, d))

    total_mb = sum(p.stat().st_size for p, _ in verified) / 1024 / 1024
    print()
    print("  ✅ 有加密副本: %d 个 / %.1f MB" % (len(verified), total_mb))
    if unsafe:
        print("  ⚠️ 无加密副本（保留不删）:")
        for p, _ in unsafe:
            print("      %s" % p.name)

    # 删除有加密副本的那些
    print()
    print("  === 删除明文 ===")
    deleted = 0
    for p, _ in verified:
        try:
            p.unlink()
            deleted += 1
        except Exception as e:  # noqa: BLE001
            print("    ❌ 删不掉: %s (%r)" % (p.name, e))
    print("  已删 %d 个文件 / %.1f MB" % (deleted, total_mb))

    # 清空目录树（如果只剩空目录）
    if unsafe:
        print("  隔离区保留（还有 %d 个未加密文件）" % len(unsafe))
    else:
        shutil.rmtree(HOLD, ignore_errors=True)
        print("  ✅ 隔离区目录已移除" if not HOLD.exists() else "  ⚠️ 目录删不掉")

    # ---- 复查：全盘还有没有明文样本 ----
    print()
    print("  === 复查：_evidence 下还有没有明文样本 ===")
    left = []
    for p in BASE.rglob("*"):
        if not p.is_file():
            continue
        if p.suffix.lower() in (".exe", ".dll", ".dat") or p.name == "cfg.ini":
            if ENC in p.parents:
                continue        # 加密包本身跳过
            left.append(p)
    if left:
        print("  ⚠️ 仍有 %d 个:" % len(left))
        for p in left:
            print("      %s" % p.relative_to(BASE))
    else:
        print("  ✅ 没有明文样本残留（只剩加密包）")

    # ---- 加密包与密码文档 ----
    print()
    print("  === 加密包状态 ===")
    for f in sorted(ENC.iterdir()):
        print("    %8.1f KB  %s" % (f.stat().st_size / 1024, f.name))

    return 0


if __name__ == "__main__":
    sys.exit(main())
