# -*- coding: utf-8 -*-
"""压回 2 页：精简场景描述和自评。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def set_text(para, text):
    if para.runs:
        b = para.runs[0].bold
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
            run.bold = b
    else:
        para.text = text


idx = {}
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t.startswith('· 场景一'):
        idx['s1'] = i
    elif t.startswith('· 场景二'):
        idx['s2'] = i
    elif t.startswith('· 场景三'):
        idx['s3'] = i
    elif t.startswith('· 有验证习惯'):
        idx['e2'] = i
    elif t.startswith('· 能诚实评估边界'):
        idx['e3'] = i
    elif t.startswith('· 安全实战'):
        idx['e4'] = i

print("定位：", idx)
print()

NEW = {
    's1': ("· 场景一 · 双进程状态打架：CLI 与 Web 同时改配置时后写覆盖先写。"
           "4 进程各写 25 次只留 22——78% 丢失。定位到「读-改-写」无互斥后，"
           "自研跨进程同步层：文件锁（msvcrt/fcntl 双实现）包住整个读-改-写，"
           "加 mtime 检测避免用旧缓存，临时文件+原子替换避免读到半截文件。"
           "同样测试 100/100，丢失率 78% → 0%。"),
    's2': ("· 场景二 · 大模型输出说到一半断了：剧本 JSON 偶被截断，40 镜白跑。"
           "改成三级回落：直接解析 → 截取花括号区间 → 扫描未闭合括号回退到最近"
           "安全断点再补齐。关键是修复后必须显式告警「丢弃多少、还剩几镜」，"
           "绝不悄悄返回残缺脚本。"),
    's3': ("· 场景三 · 危险操作必须能撤回：误删一整集产出后，把 18 类破坏性"
           "操作全改走同一流程：二次确认（显示影响预览）→ 一次性令牌（参数哈希"
           "绑定，篡改即拒）→ 移入回收站（保留 7 天）→ 飞书通知。回滚不直接覆盖，"
           "先做六重校验（版本存在性、文件完整性、任务运行态、内容一致性、"
           "差异统计、磁盘空间），再按时序策略处理。"),
    'e2': ("· 有验证习惯：不轻信「看起来能跑」。122 个接口、并发场景、安全边界"
           "都写了脚本实测，因此发现并修复 14 个缺陷——包括自己引入的。"),
    'e3': ("· 能诚实评估边界：清楚项目验证到什么程度。把实测撞到的模型限制单独"
           "整理成文档（10 条，含种子不可复现、写实度隐私阈值、双人手部崩坏率），"
           "而不是只写顺利的部分。"),
    'e4': ("· 安全实战：曾对一起真实木马感染事件做完整处置——证据固定、样本分析、"
           "C2 域名封堵（78 个）、材料提交杀毒厂商、产出事件报告。"
           "对「系统被攻破后长什么样」有一手认知，直接影响了我把回滚、确认令牌、"
           "软删除做进漫剧平台的决策。"),
}

for key, text in NEW.items():
    if key in idx:
        old_len = len(doc.paragraphs[idx[key]].text)
        set_text(doc.paragraphs[idx[key]], text)
        print("✅ %s  %d → %d 字" % (key, old_len, len(text)))

doc.save(str(P))
print()
print("✅ 已保存")
