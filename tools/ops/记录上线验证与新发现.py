# -*- coding: utf-8 -*-
"""记录上线验证结果 + 新增发现 D19（服务器系统安全更新未打）。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    if "D19" in t:
        print("  - 已有 D19")
        return
    block = """
---

## 七、上线后新发现（2026-12-06 部署验证时）

### D19 · 服务器系统有 12 个待装安全更新（1 个 Critical）

```
证据：登录时 dnf 提示
    Updates Information Summary: available
        12 Security notice(s)
        1 Critical Security notice(s)
        8 Important Security notice(s)
        3 Moderate Security notice(s)
影响：应用层加固做得再多，系统层的 CVE 不补就还在裸奔（比如 OpenSSL/内核提权）。
      这是比 MySQL 5.7 EOL 更直接的暴露面。
修法：维护窗口内 dnf upgrade-minimal --security（只装安全更新，不动大版本），
      装完重启一次，然后 systemctl status it-monitor + /health 验证。
      注意：升级前先确认有快照/备份（阿里云控制台打快照最稳）。
工时：30 分钟（含验证），但**需要停机窗口**
```

### 上线验证结果（2026-12-06 23:55）

```
✅ 新版本已上线：/www/wwwroot/app.py 59972 字节，服务 23:52:22 重启
✅ /metrics 正常输出 Prometheus 文本
✅ 自监控指标工作：scan_total=5、scan_stale=0、scan_age_seconds=58、
   scan_stale_flag=0 —— 定时巡检活着
✅ 设备状态采集正常：online=1 / offline=4
⏳ 待确认：4 台离线是否真实（需在页面看 RCA 诊断结论）
```

> 这一段是「为什么文档要跟着上线走」的例子：
> 不记录的话，两个月后没人知道 12 月 6 日那版到底验证过什么。
"""
    t = t.rstrip("\n") + "\n" + block
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：新增 D19 + 上线验证结果")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "系统安全更新" in t:
        print("  - 运维手册 已更新")
        return
    section = """
---

## 十一、系统安全更新（D19）

```bash
# 先看有哪些（只读）
dnf check-update --security

# 维护窗口内装（只装安全更新，不升级大版本）
dnf upgrade-minimal --security -y

# 装完重启（内核/glibc 更新必须重启才生效）
reboot
# 起来后验证
systemctl status it-monitor --no-pager
curl -s http://127.0.0.1:5000/health
```

**注意**：
```
· 升级前在阿里云控制台打快照（比任何备份都靠谱）
· 不要用 dnf update（会升大版本，可能连带升 MySQL/PHP）
· 重启后确认 MySQL 也起来了：systemctl status mysqld
```
"""
    p.write_text(t.rstrip("\n") + "\n" + section, encoding="utf-8")
    print("  ✅ 运维手册：加「系统安全更新」")


def main():
    defects()
    ops_manual()
    return 0


if __name__ == "__main__":
    sys.exit(main())
