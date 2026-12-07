# -*- coding: utf-8 -*-
"""把 2026-12 整改后的新数字同步进简历与作品说明的 docx。

为什么要改：
    01_简历、02_作品说明里还写着「49 项功能已实现 45 项」「32 条用例 + 22 条 pytest」，
    而监控项目现在已经是「10 类 47 项 / 22 集成 + 76 单元 / 15 指标 / 全站 HTTPS」。
    面试官对着简历问细节，数字对不上很扣分。

编辑方式：这三个段落都只有一个承载文本的 run（其余是空 run），
         所以直接替换 run.text，字体/字号/加粗样式保持不变 —— 比整段重写安全。
"""
import sys
from pathlib import Path

from docx import Document

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\求职材料")


def replace_in_para(para, old, new, label):
    """在段落的 run 里做子串替换（保持样式）。"""
    for run in para.runs:
        if old in run.text:
            run.text = run.text.replace(old, new, 1)
            print("  ✅ %s" % label)
            return True
    print("  ⚠️ 未匹配：%s" % label)
    return False


def resume():
    p = R / "01_简历_陈油波.docx"
    d = Document(str(p))
    paras = d.paragraphs

    # P039 功能数口径
    replace_in_para(paras[39],
                    "49 项功能已实现 45 项，含 Web 端与安卓 App 双端。",
                    "10 类 47 项功能，含 Web 端与安卓 App 双端、全站 HTTPS。",
                    "简历 P039：功能数 + HTTPS")

    # P043 安全与质量：初始密码 + 测试口径
    replace_in_para(paras[43],
                    "会话密钥启动时随机生成（杜绝默认值）",
                    "初始密码随机生成 + 首次登录强制改密、会话密钥随机生成（杜绝默认值）",
                    "简历 P043：补强制改密")
    replace_in_para(paras[43],
                    "32 条功能用例 + 22 条 pytest 接口自动化（smoke / security）+ pytest-html 报告",
                    "22 条接口集成 + 76 条单元用例（GitHub Actions 每次提交自动跑）",
                    "简历 P043：测试口径")

    # P044 运维工程化：补指标与自检
    replace_in_para(paras[44],
                    "/health 同时探服务与数据库、",
                    "/health 同时探服务与数据库、/metrics 15 个指标 + 每 5 分钟自检「巡检是否停摆」、",
                    "简历 P044：补指标与自检")

    d.save(str(p))
    print("  ── 已保存 %s" % p.name)


def portfolio():
    p = R / "02_作品说明.docx"
    d = Document(str(p))
    ok = False
    for para in d.paragraphs:
        if "32 条用例 + 22 条 pytest 自动化" in para.text:
            ok = replace_in_para(para,
                                 "32 条用例 + 22 条 pytest 自动化",
                                 "22 条接口集成用例 + 76 条单元用例（CI 自动跑）",
                                 "作品说明：测试口径")
    # 表格里如果也有监控数字
    for tb in d.tables:
        for row in tb.rows:
            for cell in row.cells:
                for para in cell.paragraphs:
                    if "32 条用例" in para.text:
                        ok = replace_in_para(para, "32 条用例 + 22 条 pytest 自动化",
                                             "22 条接口集成用例 + 76 条单元用例（CI 自动跑）",
                                             "作品说明表格：测试口径") or ok
    d.save(str(p))
    print("  ── 已保存 %s（命中：%s）" % (p.name, ok))


def main():
    resume()
    portfolio()
    return 0


if __name__ == "__main__":
    sys.exit(main())
