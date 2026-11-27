# -*- coding: utf-8 -*-
"""修复：项目状态粗体 + 压回 2 页。"""
import sys

sys.stdout.reconfigure(encoding='utf-8')

from docx import Document
from docx.shared import Pt
from pathlib import Path

P = Path(r'D:\deepseek文件区\resume\chen-aigc_AI漫剧管线架构_简历.docx')
doc = Document(str(P))


def set_plain(para, text):
    """写入文字，强制非粗体。"""
    if para.runs:
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
            run.bold = False
    else:
        para.text = text


def set_plain_keep(para, text):
    """写入文字，保持原有的粗体状态。"""
    if para.runs:
        first_bold = para.runs[0].bold
        for j, run in enumerate(para.runs):
            run.text = text if j == 0 else ""
            run.bold = first_bold
    else:
        para.text = text


# 定位
idx = {}
for i, p in enumerate(doc.paragraphs):
    t = p.text.strip()
    if t.startswith('· 项目状态'):
        idx['status'] = i
    elif t.startswith('· 场景一'):
        idx['s1'] = i
    elif t.startswith('· 场景二'):
        idx['s2'] = i
    elif t.startswith('· 场景三'):
        idx['s3'] = i
    elif t.startswith('· 用量审计'):
        idx['usage'] = i
    elif t.startswith('· 画风治理'):
        idx['style'] = i
    elif t.startswith('· 能诚实评估边界'):
        idx['eval3'] = i

print("定位：", idx)
print()

# ---- 项目状态：去粗体 + 缩短 ----
if 'status' in idx:
    STATUS = ("· 项目状态：已完成端到端真实产出——火山方舟 Seedream 5.5 出图"
              "（¥0.20/张）、Seedance 2.5-flash 首帧图生视频（约 ¥1.0/秒）、"
              "豆包语音 2.0 配音（4.5 元/万字符），产出《断剑月白》第一章 "
              "21 镜图文素材、18 句带情绪配音与 85 秒成片，单集成本精确落库。"
              "累计调用百余次并据此校准预算模型。")
    set_plain(doc.paragraphs[idx['status']], STATUS)
    print("✅ 项目状态：去粗体 + 缩短")

# ---- 场景一二三：各缩 1 行 ----
if 's1' in idx:
    S1 = ("· 场景一 · 双进程状态打架：CLI 调参数、Web 看效果，两边同时改配置时"
          "后写会静默覆盖先写。自测 4 进程各写 25 次，只留下 22——78% 写入丢失。"
          "逐层排查：先怀疑磁盘缓存（否）、再怀疑 JSON 序列化（否），最终定位在"
          "「读-改-写」三步之间无互斥。自研跨进程状态同步层：文件锁（Windows "
          "msvcrt / Linux fcntl 双实现）包住整个读-改-写，加 mtime 变更检测避免"
          "用旧缓存，临时文件+原子替换避免读到半截文件。同样测试 100/100。")
    set_plain_keep(doc.paragraphs[idx['s1']], S1)
    print("✅ 场景一精简")

if 's2' in idx:
    S2 = ("· 场景二 · 大模型输出说到一半断了：剧本阶段 JSON 偶被截断，整条流水线"
          "直接失败，40 镜白跑。原解析器只有「成功或抛异常」两种结局。改成三级"
          "回落：直接解析 → 截取花括号区间 → 括号栈回溯修复；第三级会扫描未闭合"
          "的 { 和字符串状态，回退到最近安全截断点再补齐括号。关键是修复后必须"
          "显式告警「丢弃多少内容、还剩几个镜头」，绝不悄悄返回残缺脚本。")
    set_plain_keep(doc.paragraphs[idx['s2']], S2)
    print("✅ 场景二精简")

if 's3' in idx:
    S3 = ("· 场景三 · 危险操作必须能撤回：批量删除清理测试数据时误删一整集产出，"
          "当时无任何恢复手段。之后把 18 类破坏性操作全部改走同一流程：前端二次"
          "确认（显示影响预览）→ 申请一次性令牌（参数哈希绑定，篡改即拒绝）→ 移入"
          "回收站（保留 7 天）→ 飞书通知。回滚不直接覆盖，先做六重校验：版本"
          "存在性、文件完整性、任务运行态、内容一致性、差异统计、磁盘空间；"
          "有任务在跑时按四种策略处理（阻断/等待/取消/强制）。")
    set_plain_keep(doc.paragraphs[idx['s3']], S3)
    print("✅ 场景三精简")

# ---- 自我评价第三条精简 ----
if 'eval3' in idx:
    E3 = ("· 能诚实评估边界：清楚项目验证到什么程度、哪些部分只有架构没有真实"
          "数据支撑，不做超出实际的表述。对 AI 内容生产的工程化问题有持续兴趣"
          "——模型能力会变，但「异构能力的编排、结果的可控与可追溯」是长期问题。")
    set_plain_keep(doc.paragraphs[idx['eval3']], E3)
    print("✅ 自我评价精简")

doc.save(str(P))
print()
print("✅ 已保存")
