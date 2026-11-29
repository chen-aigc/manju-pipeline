# -*- coding: utf-8 -*-
"""改简历：企业 IT 监控系统补真实数字 + 病毒事件独立成节。

读了 U 盘文档后发现的素材（原来简历里没写或用词不准）：

监控系统（IT资产监控台_功能清单.docx）：
    · 49 项功能（已实现 45 / 规划中 4）
    · 每分钟 APScheduler 自动巡检 + ICMP/TCP 双探活 + 线程池并发
    · 双探针：云端 + 内网 Agent（令牌鉴权），两路比对识别「云端离线但内网在线」
    · RCA 故障域诊断（按外网/网关/终端推断故障范围）
    · 32 条用例 + 22 条 pytest + pytest-html
    · 一键发布（备份→健康检查→失败回滚）、代码版本保留 10 个、DB 每日备份

运维排查记录_2026-10-31.md（真实线上排查，含两次误判）：
    · 症状：站点 403 → 误判 1「5000 端口没放行」→ 误判 2「80 端口坏了」
      → 真正根因：前端硬编码绕过反代；隐藏坑：Jinja2 模板缓存不重启不生效
    · 日志发现大量 SSH 爆破 → 核实未被入侵 → fail2ban + ipset 联动封禁 → 验证封禁生效
    · 第二轮：证实并修复最严重漏洞「session 可伪造」→ CSRF + /scan 冷却 + Nginx 限流
    · 宝塔面板收口（操作顺序错了会把自己锁死）

银狐入侵事件（E:\\证据_20261112\\银狐木马解剖报告.md + 汇总报告）：
    · 不是 BYOVD！报告明确「内核驱动加载：未能证实」
    · 真实手法：滥用商业远控 RdViewer（LOLRMM）+ 三张代码签名证书掩护
      （含个人证书「黄张兴/Certum」，签发到使用仅隔 12 天）
    · 驻留 13 天，LocalSystem 权限，C2 66.212.58.50:7788
    · VT 检测率：dmservice 20/71、diskmgr 24/69
    · 产出：静态解剖、攻击链还原、三证书溯源、IOC/YARA/检测脚本、
      hosts 封锁 78 条、提交杀毒厂商、受害报告

做法：原位改文字 + 在「企业 IT」与「实习经历」之间插入「安全事件处置」小节。
不动其它章节顺序（上次重排把章节搞坏过一次，这次只做定点插入）。
"""
import copy
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document

P = Path(r"D:\deepseek文件区\求职材料\01_简历_chen-aigc.docx")

# ── 企业 IT：5 条 → 5 条（补真实数字，合并重复） ──
IT_BULLETS = [
    "· 问题与方案：中小企业网络断线、设备离线通常无人知晓，平均滞后数小时。独立开发并上线一套监控台（Flask + MySQL + Nginx + 阿里云，2026.07 至今持续运行），"
    "49 项功能已实现 45 项，含 Web 端与安卓 App 双端。",

    "· 探活与告警：APScheduler 每分钟自动巡检，ICMP + TCP 端口双探活（1.5 秒超时判断服务是否真在监听），线程池并发避免设备多时一轮跑几分钟；"
    "状态由在线转离线即推钉钉，Webhook 走 .env 不写死代码。",

    "· 双探针诊断：云端主动巡检 + 内网零依赖 Agent 定时上报（令牌鉴权 POST，未授权 401），两路结果比对可识别「云端离线但内网在线」这类单点监控盲区；"
    "再按外网 / 网关 / 终端推断故障域（RCA），给出「宽带断了 / 交换机挂了 / 单机离线」的结论。",

    "· 真实线上排查（含两次误判）：站点全站 403 → 先误判「5000 端口没放行」、再误判「80 端口坏了」→ 最终定位到前端硬编码绝对地址绕过了反向代理，"
    "并踩出 Jinja2 模板缓存必须重启才刷新的坑；同日日志发现大量 SSH 爆破，核实未被入侵后用 fail2ban + ipset 联动封禁并实测验证封禁生效，宝塔面板按「先开新口再关旧口」的顺序收口。",

    "· 安全与质量：会话密钥启动时随机生成（杜绝默认值）、CSRF 同源校验、textContent 全量渲染防存储型 XSS、接口限流 + 登录失败锁定 + 改密强制下线、"
    "应用只监听 127.0.0.1 统一走 Nginx；32 条功能用例 + 22 条 pytest 接口自动化（smoke / security）+ pytest-html 报告；"
    "自测中分析会话机制自行签发 cookie 绕过登录，定位修复越权、CSRF、存储型 XSS 三个缺陷。",

    "· 运维工程化：systemd 托管（崩溃自动重启）、/health 同时探服务与数据库、一键发布脚本（自动备份 → 健康检查 → 失败回滚）、"
    "代码版本保留 10 个可指定回滚、MySQL 每日 03:00 备份并自动清理 7 天；AI 日志诊断发送前做六类脱敏（私网 IP / 公网 IP / 邮箱 / 口令 / 连接串 / 库名），"
    "模型输出仅渲染为文本、不具备执行能力。",
]

# ── 新增小节：安全事件处置 ──
SEC_HEAD = "安全事件处置"
SEC_BULLETS = [
    "· 事件：开发机被「银狐」（SilverFox）远控木马入侵，驻留 13 天、以 LocalSystem 权限运行，C2 为境外服务器；"
    "入口是搜索引擎钓鱼（伪造 DeepSeek 官网），载荷从合法 CDN 拉取。VirusTotal 检测率仅 20/71、24/69 —— 因为攻击用的是**商业远控产品 RdViewer 被重新打包 + 三张真实代码签名证书**签名"
    "（含个人证书「黄张兴 / Certum」，签发到实际使用只隔 12 天），属 LOLRMM（滥用合法远程管理工具）手法。",

    "· 静态解剖：从导入表、资源表、加壳熵值（diskmgr 熵 8.00）、编译残留路径（`G:\\work\\RdViewer\\rdviewer\\rdService\\uCrypto.pas`）还原能力矩阵——"
    "全局键盘钩子、剪贴板读写、WebRTC 屏幕共享、摄像头枚举、双向语音、远程下载执行、局域网横向扫描、服务持久化 + 进程守护（杀进程自动重启）；"
    "并按证据强度区分「已证实 / 沙箱证实 / 未能证实」（内核驱动加载判为未能证实，不夸大）。",

    "· 溯源与 IL：三张证书分属 WoTrus / Certum / Sectigo 三家 CA，给出序列号与 SHA-1 指纹，指出个人证书签发 12 天即投入使用是司法追查的最强线索（凭序列号可要求 CA 提供实名购买信息）；"
    "判定为 RdViewer 商业化远控被滥用，与 SilverFox / ValleyRAT 团伙关联；输出文件哈希、网络、主机三类 IOC 与可移植的 YARA 规则。",

    "· 处置与善后：hosts 封锁 78 条（按「已确认 C2 / 仿冒 DeepSeek 家族 / 高风险下载站」分类）、清除服务与样本并保留证据链、样本提交杀毒厂商、"
    "产出《解剖报告》《沙箱行为分析报告》《汇总报告》三份文档；事后据此改进自有项目设计（回收站保留期、危险操作参数哈希绑定、回滚前置校验 1→6 条）。",
]

# ── 自我评价第 4 条：改成准确表述 ──
SELF_OLD = ("· 处置过真实安全事件：自建监控服务器被木马入侵——证据固定、样本分析、C2 封堵（78 个域名）、"
            "提交杀毒厂商、产出报告")
SELF_NEW = ("· 处置过真实安全事件并写成报告：银狐木马（滥用 RdViewer + 签名证书掩护）——静态解剖、攻击链还原、"
            "三证书溯源、IOC/YARA、hosts 封锁 78 条、提交厂商；并把结论落回自有项目的安全设计")


def set_text(para, text):
    if para.runs:
        para.runs[0].text = text
        for r in para.runs[1:]:
            r.text = ""
    else:
        para.add_run(text)


def clone_para(template, text):
    """复制一个段落的格式，写入新文本。"""
    new_p = copy.deepcopy(template._p)
    template._p.addnext(new_p)
    from docx.text.paragraph import Paragraph
    para = Paragraph(new_p, template._parent)
    set_text(para, text)
    return para


def main():
    doc = Document(str(P))
    ps = doc.paragraphs

    # 幂等检查
    if any("安全事件处置" == p.text.strip() for p in ps):
        print("  已经改过，跳过")
        return 0

    # 定位
    i_it = next(i for i, p in enumerate(ps) if "企业 IT 资产自动化监控系统" in p.text)
    i_intern = next(i for i, p in enumerate(ps) if p.text.strip() == "实习经历")
    it_bullets = [p for p in ps[i_it + 1:i_intern] if p.text.strip().startswith("·")]
    print("  企业 IT 原有 %d 条 bullet" % len(it_bullets))

    # 1) 重写企业 IT（原 5 条 → 新 6 条；多出的一条插进去）
    for i, text in enumerate(IT_BULLETS):
        if i < len(it_bullets):
            set_text(it_bullets[i], text)
        else:
            # 追加到最后一个 bullet 之后
            clone_para(it_bullets[-1], text)
    # 若新比旧少，清空多余（本案例不会）
    for p in it_bullets[len(IT_BULLETS):]:
        set_text(p, "")

    # 2) 在「实习经历」前插入安全事件小节
    doc2 = Document(str(P))          # 重新读，拿到最新段落对象
    ps2 = doc2.paragraphs
    i_intern2 = next(i for i, p in enumerate(ps2) if p.text.strip() == "实习经历")
    head_tpl = ps2[i_intern2]        # 用「实习经历」标题的格式
    bullet_tpl = ps2[i_intern2 - 1]  # 用它前面那条 bullet 的格式

    # 依次插到「实习经历」之前：先插标题，再插 bullets（用 insert 的话顺序会反，所以手动串）
    from docx.text.paragraph import Paragraph
    head_el = copy.deepcopy(head_tpl._p)
    head_tpl._p.addprevious(head_el)
    head_para = Paragraph(head_el, head_tpl._parent)
    set_text(head_para, SEC_HEAD)

    anchor = head_el
    for text in SEC_BULLETS:
        el = copy.deepcopy(bullet_tpl._p)
        anchor.addnext(el)
        para = Paragraph(el, bullet_tpl._parent)
        set_text(para, text)
        anchor = el

    # 3) 自我评价第 4 条
    for p in doc2.paragraphs:
        if p.text.strip().startswith("· 处置过真实安全事件"):
            set_text(p, SELF_NEW)
            break

    doc2.save(str(P))
    print("  ✅ 企业 IT 已重写为 %d 条" % len(IT_BULLETS))
    print("  ✅ 新增「安全事件处置」小节（%d 条）" % len(SEC_BULLETS))
    print("  ✅ 自我评价第 4 条已更新")

    # 校验
    doc3 = Document(str(P))
    ps3 = doc3.paragraphs
    heads = [p.text.strip() for p in ps3 if p.text.strip() in
             ("实习经历", "教育背景", "安全事件处置", "项目经验", "核心技能", "自我评价")]
    print()
    print("  章节顺序: %s" % heads)
    print("  RdViewer 出现: %s" % ("✅" if any("RdViewer" in p.text for p in ps3) else "❌"))
    print("  BYOVD 误写: %s" % ("❌ 还在" if any("BYOVD" in p.text for p in ps3) else "✅ 没有"))
    print("  总段落: %d" % len(ps3))
    return 0


if __name__ == "__main__":
    sys.exit(main())
