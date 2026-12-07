# -*- coding: utf-8 -*-
"""收尾：把监控 README 更新到最新事实（测试数、结构、HTTPS、指标、已知限制）。

为什么必须改：
    README 是别人（面试官/客户/未来的自己）第一眼看的文件。
    现在里面还有三处过期表述：
        · "共 22 条用例"           → 实际 22 集成 + 76 单元（CI 自动跑）
        · "业务站目前是 HTTP"       → 2026-12-07 已上 HTTPS（强制跳转 + HSTS）
        · 项目结构里没有 tests/test_units.py / .github / LICENSE / THIRD_PARTY_NOTICES
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

README = Path(r"D:\deepseek文件区\github-it-monitor\README.md")


def patch(t, old, new, label):
    if old not in t:
        print("  ⚠️ 未匹配：%s" % label)
        return t
    print("  ✅ %s" % label)
    return t.replace(old, new, 1)


def main():
    t = README.read_text(encoding="utf-8")

    # ① 项目结构补全
    t = patch(t,
              "├── tests/test_api.py       # 22 条接口自动化用例",
              "├── tests/test_api.py       # 22 条接口集成用例（打真实服务）\n"
              "├── tests/test_units.py     # 76 条单元用例（不连库，CI 自动跑）\n"
              "├── .github/workflows/ci.yml # GitHub Actions：每次提交跑单测\n"
              "├── LICENSE                 # MIT\n"
              "├── THIRD_PARTY_NOTICES.md  # 第三方组件与图标署名（Bootstrap / Font Awesome）",
              "项目结构：补单测 / CI / LICENSE / 第三方声明")

    # ② 测试数
    t = patch(t,
              "共 22 条用例，覆盖鉴权校验、设备 CRUD、CSRF 拦截、限流触发、探针令牌、XSS 存储等。",
              "共 **22 条集成 + 76 条单元** 用例：\n\n"
              "- 集成（`test_api.py`）：鉴权校验、设备 CRUD、CSRF 拦截、限流触发、探针令牌、XSS 存储\n"
              "- 单元（`test_units.py`）：六类脱敏、探活判定、巡检告警、自检状态机、告警三层兜底、"
              "Key 存储、连接复用、巡检锁\n"
              "- CI：GitHub Actions 每次提交跑单元测试（不依赖数据库）",
              "测试章节：22 集成 + 76 单元")

    # ③ 已知限制：HTTP → 已上 HTTPS
    t = patch(t,
              "- 业务站目前是 HTTP，绑定域名后可接入 HTTPS",
              "- ~~业务站目前是 HTTP~~ → **已上 HTTPS**（`chen-itops.cn`，Let's Encrypt 自动续期，"
              "强制跳转 + HSTS + 安全响应头 + Cookie Secure）",
              "已知限制：HTTP → 已上 HTTPS")
    t = patch(t,
              "- MySQL 5.7 已停止官方支持，后续计划升级 8.0",
              "- MySQL 5.7 已停止官方支持。评估过升级 8.0：本机 896MB 内存不足以跑双实例或稳妥升级，"
              "决定暂不升（触发条件：有外部客户 / 换 2C4G / 迁云数据库），"
              "详见 `docs/缺陷清单.md` 的 D4",
              "已知限制：MySQL 说明补评估结论")

    # ④ 核心能力：补可观测性一节（在「运维」之前）
    t = patch(t,
              "### 运维\n",
              "### 可观测性\n\n"
              "- `/metrics` 暴露 15 个 Prometheus 指标（巡检轮次/耗时/最后巡检时间/设备在线离线数/\n"
              "  告警成败/断连重建/落盘积压…），默认只允许 127.0.0.1 抓取\n"
              "- **自检任务**每 5 分钟判断「巡检是否停摆」（阈值 300 秒），停摆推告警、恢复推通知；\n"
              "  这个检查独立于巡检本身 —— 否则巡检停了它也不会执行\n"
              "- 告警三层兜底：主渠道重试 → 备用渠道 → 落盘后每 5 分钟补发（上限 500 条）\n\n"
              "### 运维\n",
              "核心能力：新增「可观测性」一节")

    README.write_text(t, encoding="utf-8")
    print("  ── README 现在 %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
