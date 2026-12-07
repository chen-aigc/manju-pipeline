# -*- coding: utf-8 -*-
"""补两份文档：安卓证书口径（云端 vs 自有）+ 1.1.1 换图标说明。

为什么必须写下来：
    这次差点让用户改用「自有证书」重新打包 —— 那会换签名，
    导致「应用未安装 / 签名冲突」，只能卸载重装。
    查旧 APK 的签名才确认：1.1.0 用的是 **DCloud 云端证书**
    （证书 subject 是 O=Android + 一长串随机 CN，不是自建名字）。
    这种事实必须落文档，否则下次又猜。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def android_doc():
    p = R / "docs/安卓App-Android15修复记录.md"
    t = p.read_text(encoding="utf-8")
    if "证书口径" in t:
        print("  - 安卓文档已有证书说明")
        return
    section = """
---

## 证书口径：一直用 DCloud 云端证书（别换）

**怎么确认的**：从 `资产监控_uni版_v1.1.0_20261204.apk` 里解出签名块（`META-INF/*.RSA`）看证书主体：

```
subject = C=CN, O=Android, OU=Android, CN=N18J9L8Km...（一长串随机串）
```

`O=Android` + 随机长串 CN 是 **DCloud 云端证书**的特征（自建证书的 CN 是你自己填的名字）。
另外工程里的 `unpackage/cache/cloudcertificate/package.keystore` 只是**云端证书的本地缓存**，
不是自有证书的存放位置 —— 这点容易误判。

**结论**：

```
· 后续所有版本继续选「使用云端证书」（HBuilderX 会复用 DCloud 账号下那一份）
· 换证书 = 换签名 → 覆盖安装失败（提示「应用未安装」/ 签名冲突）→ 只能卸载重装
· 本项目是自用 + 演示，不上应用商店，云端证书足够，还省掉「keystore 密码丢失」的风险
  （自有证书更适合要上架的场景）
```

---

## 1.1.1（2026-12-07）：更换 App 图标

```
图标设计：深蓝底 + 白色机柜 + 青色 270° 断点弧 + 左侧网络拓扑
源图 2048×1832（非正方形）→ 中心裁切 1832×1832 → 1024×1024 母版
生成档位：72 / 96 / 144 / 192（hdpi~xxxhdpi）+ 1024 商店图
落位：unpackage/res/icons/；manifest.json 写入 app-plus.distribute.icons
版本号：1.1.0 (110) → 1.1.1 (111)，提高 versionCode 才能覆盖安装
```

**装完图标没变？** 那是 launcher 缓存：长按图标 → 应用信息 → 清除缓存，或重启桌面。
"""
    p.write_text(t.rstrip("\n") + "\n" + section, encoding="utf-8")
    print("  ✅ 安卓文档：补证书口径 + 1.1.1 换图标")


def file_guide():
    p = R / "docs/文件说明.md"
    t = p.read_text(encoding="utf-8")
    old = "| `deploy/android/资产监控_uni版_v1.1.0_20261204.apk` | 用 HBuilderX 打包的安卓端（14 MB） |"
    new = ("| `deploy/android/资产监控_uni版_v1.1.1_20261207.apk` | 用 HBuilderX 打包的安卓端（v1.1.1，换新图标；"
           "云端证书签名，需与旧版同证书覆盖安装见 `docs/安卓App-Android15修复记录.md`） |")
    if old in t:
        t = t.replace(old, new, 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 文件说明：APK 条目指向 v1.1.1")
    else:
        print("  - 文件说明里没有 v1.1.0 条目（打包后我再补）")


def main():
    android_doc()
    file_guide()
    return 0


if __name__ == "__main__":
    sys.exit(main())
