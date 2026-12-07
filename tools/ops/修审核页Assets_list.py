# -*- coding: utf-8 -*-
"""修「审核页报 Assets.list is not a function」。

现象：
    漫剧工厂 → 内容 → 审核，页面直接显示「页面加载失败：Assets.list is not a function」。

根因：
    前端拆成 27 个模块那次重构里，api.js 的 Assets 只保留了
    get / detail / replace / restore，漏了 list。
    但 views/audit.js 里仍在调用 Assets.list(name, chapter) ——
    这个端点和 Assets.get 是**同一个** URL（GET /api/assets/{name}/{chapter}，
    返回该章节全部镜头素材），只是语义上 audit 在「列一遍」，assets 页在「取整体」。

修法：
    在 api.js 的 Assets 里补 list 别名（指向同一端点），并写清为什么保留两个名字。
    同时加一条测试（tests/test_frontend_api_calls.py）防止再漏。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

API = Path(r"D:\deepseek文件区\manju\src\manju\web\static\app\js\api.js")

OLD = """export const Assets = {
  get: (name, chapter) =>
    get('/api/assets/' + encodeURIComponent(name) + '/' + chapter),"""

NEW = """export const Assets = {
  // list 和 get 是**同一个端点**（返回该项目/章节的全部镜头素材）。
  // 保留两个名字是为了让调用点读起来符合语义：
  //   audit（人工过图）在「列一遍有哪些镜」→ list
  //   assets（素材页）在「取这一章的素材整体」→ get
  // 2026-12-07 审核页报 "Assets.list is not a function"：拆模块时只留了 get，
  // 调用点没跟着改，补回 list 别名（并加 test_frontend_api_calls 防再犯）。
  list: (name, chapter) =>
    get('/api/assets/' + encodeURIComponent(name) + '/' + chapter),
  get: (name, chapter) =>
    get('/api/assets/' + encodeURIComponent(name) + '/' + chapter),"""


def main():
    t = API.read_text(encoding="utf-8")
    if "list: (name, chapter) =>" in t.split("export const Assets = {")[1][:400]:
        print("  - Assets.list 已存在")
        return 0
    if OLD not in t:
        print("  ⚠️ 锚点未匹配")
        return 1
    API.write_text(t.replace(OLD, NEW, 1), encoding="utf-8")
    print("  ✅ api.js：Assets 补 list 别名（与 get 同一端点）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
