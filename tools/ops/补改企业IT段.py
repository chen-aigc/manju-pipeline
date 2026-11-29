# -*- coding: utf-8 -*-
"""补上「企业 IT」小节的改写（上一版因保存了错误的 Document 对象而丢失）。

上一版的 bug：
    doc  = Document(P)      # 改这个
    doc2 = Document(P)      # 为了拿最新段落对象又加载了一次
    ...
    doc2.save(P)            # 保存的是 doc2 → doc 里对企业 IT 的改写全部丢失
    结果：新插入的「安全事件处置」小节进去了（它改的是 doc2），
         但企业 IT 的 5 条 bullet 还是旧文本。

这次只用一个 Document 对象，且只做：改前 5 条 + 追加第 6 条。
"""
import copy
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.text.paragraph import Paragraph

P = Path(r"D:\deepseek文件区\求职材料\01_简历_chen-aigc.docx")

IT_BULLETS = [
    "· 问题与方案：中小企业网络断线、设备离线通常无人知晓，平均滞后数小时。独立开发并上线一套监控台"
    "（Flask + MySQL + Nginx + 阿里云，2026.07 至今持续运行），49 项功能已实现 45 项，含 Web 端与安卓 App 双端。",

    "· 探活与告警：APScheduler 每分钟自动巡检，ICMP + TCP 端口双探活（1.5 秒超时判断服务是否真在监听），"
    "线程池并发避免设备多时一轮跑几分钟；状态由在线转离线即推钉钉，Webhook 走 .env 不写死代码。",

    "· 双探针诊断：云端主动巡检 + 内网零依赖 Agent 定时上报（令牌鉴权 POST，未授权 401），"
    "两路结果比对可识别「云端离线但内网在线」这类单点监控盲区；再按外网 / 网关 / 终端推断故障域（RCA），"
    "给出「宽带断了 / 交换机挂了 / 单机离线」的结论。",

    "· 真实线上排查（含两次误判）：站点全站 403 → 先误判「5000 端口没放行」、再误判「80 端口坏了」"
    "→ 最终定位到前端硬编码绝对地址绕过了反向代理，并踩出 Jinja2 模板缓存必须重启才刷新的坑；"
    "同日日志发现大量 SSH 爆破，核实未被入侵后用 fail2ban + ipset 联动封禁并实测验证封禁生效，"
    "宝塔面板按「先开新口再关旧口」的顺序收口。",

    "· 安全与质量：会话密钥启动时随机生成（杜绝默认值）、CSRF 同源校验、textContent 全量渲染防存储型 XSS、"
    "接口限流 + 登录失败锁定 + 改密强制下线、应用只监听 127.0.0.1 统一走 Nginx；"
    "32 条功能用例 + 22 条 pytest 接口自动化（smoke / security）+ pytest-html 报告；"
    "自测中分析会话机制自行签发 cookie 绕过登录，定位修复越权、CSRF、存储型 XSS 三个缺陷。",

    "· 运维工程化：systemd 托管（崩溃自动重启）、/health 同时探服务与数据库、一键发布脚本"
    "（自动备份 → 健康检查 → 失败回滚）、代码版本保留 10 个可指定回滚、MySQL 每日 03:00 备份并自动清理 7 天；"
    "AI 日志诊断发送前做六类脱敏（私网 IP / 公网 IP / 邮箱 / 口令 / 连接串 / 库名），"
    "模型输出仅渲染为文本、不具备执行能力。",
]


def set_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        para.add_run(text)


def main():
    doc = Document(str(P))
    ps = doc.paragraphs

    i_it = next(i for i, p in enumerate(ps) if "企业 IT 资产自动化监控系统" in p.text)
    i_next = next(i for i, p in enumerate(ps)
                  if i > i_it and p.text.strip() == "安全事件处置")
    old = [p for p in ps[i_it + 1:i_next] if p.text.strip().startswith("·")]
    print("  企业 IT 现有 %d 条 bullet" % len(old))

    # 前 5 条直接覆写
    for i in range(min(len(old), len(IT_BULLETS))):
        set_text(old[i], IT_BULLETS[i])
    # 多出来的追加到第 5 条之后
    if len(IT_BULLETS) > len(old):
        anchor = old[-1]
        for text in IT_BULLETS[len(old):]:
            el = copy.deepcopy(old[-1]._p)
            old[-1]._p.addnext(el) if False else None
            anchor._p.addnext(el)
            set_text(Paragraph(el, anchor._parent), text)
            anchor = Paragraph(el, anchor._parent)

    doc.save(str(P))

    # 复查
    doc2 = Document(str(P))
    ps2 = doc2.paragraphs
    i2 = next(i for i, p in enumerate(ps2) if "企业 IT 资产自动化监控系统" in p.text)
    i3 = next(i for i, p in enumerate(ps2) if i > i2 and p.text.strip() == "安全事件处置")
    got = [p.text.strip() for p in ps2[i2 + 1:i3] if p.text.strip().startswith("·")]
    print("  改后 %d 条:" % len(got))
    for g in got:
        print("    %s" % g[:56])
    print()
    print("  含「49 项功能」: %s" % ("✅" if any("49 项功能" in g for g in got) else "❌"))
    print("  含「两次误判」: %s" % ("✅" if any("两次误判" in g for g in got) else "❌"))
    print("  总段落: %d" % len(ps2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
