# -*- coding: utf-8 -*-
"""给运维手册补「内网探针部署与维护」一节（今晚实测踩到的坑）。

坑：页面上新增设备后，如果不同步加进 agent.json 的 targets，
「内网」列永远是 —，人会以为探针坏了。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

DOC = Path(r"D:\deepseek文件区\github-it-monitor\docs\运维手册.md")

SECTION = """
---

## 十二、内网探针：部署与目标维护（2026-12-07 实测）

### 部署（在能访问内网设备的那台机器上）

```bash
cp agent.json.example agent.json
# 填 server（云端地址，走 80/443 反代，不要写 :5000）、token、targets
python probe_agent.py --once      # 先测一轮，看到「上报成功」再常驻
python probe_agent.py             # 常驻，每 60 秒一轮
```

**Windows 上**：项目里有 `启动探针.bat`，双击即可；把它的快捷方式放进
`shell:startup` 就开机自启。探针自己写 `probe.log`（1MB 轮转），不依赖 shell 转日志。

**token 必须与云端 `.env` 的 `PROBE_TOKEN` 一致** —— 不一致时云端返回 401，
探针日志会写「上报失败：status=401 探针令牌错误」。

### 最常见的坑：新增设备后忘了加目标

```
页面「内网」列显示 —（不是 ❌），说明这个目标**从来没有探针上报过**。
原因只有一个：agent.json 的 targets 里没有它。

改 agent.json → 重启探针即可。targets 支持 IP / 域名，tcp_ports 里填端口
（0 表示只 ping 不测端口）。
```

> 为什么不做成自动同步：探针是零依赖脚本，可能跑在客户内网不能出网的机器上，
> 让它主动读服务器设备列表会增加失败面。宁可手工维护一个短列表。

### 双探针结果怎么读

| 云端 | 内网 | 结论 |
|---|---|---|
| ✅ | ✅ | 正常 |
| ❌ | ✅ | **内网正常，公网不可达**（云端 ping 不到内网 IP 是常态，不算故障） |
| ✅ | ❌ | 内网侧异常（AP/交换机/终端网卡）/ 或终端只放了公网端口 |
| ❌ | ❌ | 真离线（断电、网线、设备关机） |

**告警逻辑**：只有「在线 → 离线」的转变才推钉钉，且同设备 600 秒冷却。
「云端 ❌ / 内网 ✅」不会触发告警 —— 否则每台内网设备都会天天报警。

### 排查顺序

```bash
# 1. 探针自己活着吗
tail -20 probe.log                     # 探针所在机器
# 2. 云端收到上报了吗（内网列有值 = 收到了）
curl -s http://127.0.0.1:5000/metrics >/dev/null && echo "服务在跑"
# 3. token 对不对
grep PROBE_TOKEN /www/wwwroot/.env
"""


def main():
    t = DOC.read_text(encoding="utf-8")
    if "内网探针：部署与目标维护" in t:
        print("  - 已有该节")
        return 0
    DOC.write_text(t.rstrip("\n") + "\n" + SECTION, encoding="utf-8")
    print("  ✅ 运维手册：补「内网探针：部署与目标维护」")
    return 0


if __name__ == "__main__":
    sys.exit(main())
