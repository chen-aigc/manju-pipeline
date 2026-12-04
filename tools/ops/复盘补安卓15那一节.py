# -*- coding: utf-8 -*-
"""给 07_项目复盘_完整版 增加「六点八、移动端：一次 Android 15 兼容性修复」一节。

为什么写进 07：
    07 是漫剧管线的复盘，但里面已经收了「六点五 银狐入侵」这种非管线内容——
    因为它们演示的是同一套判断方法。移动端这次故障同理：
    错误页归谁、重新打包≠修好了、技术路线是否停更，这三条判断跟管线里用的是一套。

为什么对 docx 做「插入」而不是从 md 重新生成：
    07 是 40+ 页的正式材料，重新生成排版会变（之前踩过）。
    md 和 docx 两边同步插入，字体沿用原文档（微软雅黑 10.5 / 标题 15）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

from docx import Document
from docx.shared import Pt
from docx.oxml.ns import qn

MD = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.md")
DOCX = Path(r"D:\deepseek文件区\求职材料\07_项目复盘_完整版.docx")

TITLE = "六点八、移动端：一次 Android 15 兼容性修复（监控系统）"

# ---------- 正文（md 与 docx 共用一份结构化内容） ----------
BLOCKS = [
    ("p", "写进来是因为它不是漫剧管线的事，但它演示的是同一套判断方法："
          "错误页归谁看、重新打包算不算修好、这条技术路线还在不在更新。"),

    ("h2", "现象"),
    ("p", "手机（vivo V2171A / OriginOS 15 / Android 15）打开监控 App，"
          "只显示运行时自带的错误页："),
    ("code", "We're sorry …\n"
             "请求的页面 (file:///data/user/0/plus.H507D1ACE/files/apps/\n"
             "H507D1ACE/www/index.html) 无法打开"),
    ("p", "但 Web 端全部正常，手机浏览器也能打开同一个地址 —— 说明服务端没问题，"
          "问题在 App 外壳。"),

    ("h2", "排查（每一步排掉一个可能）"),
    ("p", "1. 清 App 数据后重开 → 仍报错，排除「数据被清理」。"),
    ("p", "2. 重装同版本 APK → 仍报错，排除「安装包损坏」。"),
    ("p", "3. 解包看 assets/data/dcloud_control.xml：appid=H507D1ACE，"
          "hbuilder version=1.9.9.82692 → 发现 APPID 不属于当前 DCloud 账号。"),
    ("p", "4. 改 manifest 的 id 为账号里已有的 APPID → 云打包报「AppID 无效」，"
          "说明手改文件绕不过绑定，必须走 IDE 的「重新获取」。"),
    ("p", "5. IDE 重新获取 APPID 后打包成功，装上去 —— 还是报错。"
          "此时才意识到：APPID 只是外壳的门槛，不是故障原因。"),
    ("p", "6. 对比新旧包：体积都是 4.96 MB、都只有 4 个 .so、运行时字段没变 "
          "→ 云打包根本没换引擎。"),
    ("p", "7. 结论：5+App（HBuilder 老模板）运行时最后一次更新是 2019 年，"
          "它在 Android 10+ 的分区存储、Android 14/15 的 targetSdk 要求下"
          "解压资源包这一步会被系统拦掉，于是报 file:/// 打不开。"),

    ("h2", "根因"),
    ("p", "不是代码错，也不是配置错，是用了已经停更的运行时。"),
    ("p", "5+App 的启动流程是：把 APK 里的 assets/apps/<APPID>/www/ 解压到 "
          "/data/user/0/plus.<APPID>/files/apps/<APPID>/www/，再加载这个本地文件。"
          "Android 新版本把这个解压动作拦掉，本地文件不存在 → 报错。"),
    ("p", "而 HBuilderX 云打包纯 5+App 项目时套用的仍是那个老模板，"
          "所以「重新打包」不会换引擎。这是路线问题，不是操作问题。"),

    ("h2", "修复：迁到 uni-app 外壳"),
    ("p", "新建一个 uni-app（Vue3）工程，页面里只放一个全屏 web-view 加载远程监控台，"
          "外层再包一层兜底界面（加载失败时显示原因、目标地址和重试按钮，而不是白屏）。"),
    ("code", '<web-view v-if="url" :src="url" @error="onError"></web-view>'),
    ("p", "manifest 关键项：targetSdkVersion=34（Android 14/15 必需）、"
          "minSdkVersion=21、权限只留 INTERNET + ACCESS_NETWORK_STATE。"),
    ("p", "结果对比：旧包 4.96 MB / 4 个 .so / 无 uni-app 资源；"
          "新包 14.15 MB / 15 个 .so / 8 个 weex 引擎库 / 含 app-service.js。"
          "装机后正常进入监控台。"),

    ("h2", "三条判断"),
    ("p", "一、错误页归谁看。报错页是运行时自带的（\"We're sorry\"），不是业务代码抛的，"
          "说明请求还没进到自己的页面 —— 这时候去查业务逻辑就是白费时间。"),
    ("p", "二、重新打包不等于修好。先对比体积、.so 数量这些「引擎指纹」，"
          "确认运行时真的换了，再谈验证。否则会陷入「打了五次包、五次都还坏」的循环。"),
    ("p", "三、选型先看还在不在更新。5+App 停更、uni-app 还在维护，"
          "同一个厂商的同门产品，长期维护状态才是选它的第一理由，不是功能多少。"),
    ("p", "顺带一条：外壳 App 必须能兜底。web-view 白屏时用户拿不到任何信息，"
          "加一个「失败原因 + 地址 + 重试」的界面，排查成本会低一个量级。"),
]


def insert_md():
    t = MD.read_text(encoding="utf-8")
    if TITLE in t:
        print("  md 里已有该节，跳过")
        return False

    lines = ["", "# " + TITLE, ""]
    for kind, text in BLOCKS:
        if kind == "h2":
            lines += ["## " + text, ""]
        elif kind == "code":
            lines += ["```"] + text.split("\n") + ["```", ""]
        else:
            lines += [text, ""]
    block = "\n".join(lines)

    anchor = "# 七、没做好的地方"
    i = t.find(anchor)
    if i < 0:
        print("  ❌ 找不到锚点「七、没做好的地方」")
        return False
    t2 = t[:i] + block.lstrip("\n") + "\n" + t[i:]
    MD.write_bytes(t2.replace("\r", "").encode("utf-8"))
    print("  ✅ md 已插入")
    return True


def insert_docx():
    doc = Document(str(DOCX))
    if any(TITLE in p.text for p in doc.paragraphs):
        print("  docx 里已有该节，跳过")
        return False

    anchor = None
    for p in doc.paragraphs:
        if p.text.strip().startswith("七、没做好的地方"):
            anchor = p
            break
    if anchor is None:
        print("  ❌ docx 找不到锚点「七、没做好的地方」")
        return False

    def add(text, size=10.5, bold=False):
        para = anchor.insert_paragraph_before()
        run = para.add_run(text)
        run.font.name = "微软雅黑"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "微软雅黑")
        run.font.size = Pt(size)
        run.font.bold = bold
        return para

    add(TITLE, size=15.0, bold=True)
    for kind, text in BLOCKS:
        if kind == "h2":
            add(text, size=12.5, bold=True)
        elif kind == "code":
            for ln in text.split("\n"):
                add(ln, size=9.5)
        else:
            add(text)
    doc.save(str(DOCX))
    print("  ✅ docx 已插入")
    return True


def main():
    a = insert_md()
    b = insert_docx()
    if not (a or b):
        print("  两边都跳过，无需处理")
    return 0


if __name__ == "__main__":
    sys.exit(main())
