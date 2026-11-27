# -*- coding: utf-8 -*-
"""修多机上报的两个问题：

问题 1（安全）：没配 SPEND_REPORT_KEY 时接口完全开放
    if want_key:          # 没配就跳过校验
        ...校验

    /api/usage/report 在鉴权白名单里（子机器没有登录态，只能靠 key 认），
    所以「没配 key」等于「谁都往总账里写假数据」。
    成本统计被污染之后，预算告警、日限额全都会失灵。

    改成：没配 key 一律拒绝，告诉用户去 .env 里配。

问题 2（测试脚本）：请求头名字写错了
    服务端和客户端都是 X-Report-Key，我的测试脚本写成了 X-Spend-Key。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

n = 0


def rep(path, old, new, label):
    global n
    p = Path(path)
    t = p.read_text(encoding="utf-8")
    if old not in t:
        print("  ❌ %s" % label)
        return
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    n += 1
    print("  ✅ %s" % label)


# ---------- 1. 服务端：没配 key 就拒绝 ----------
rep(r"D:\deepseek文件区\manju\src\manju\web\server.py",
    '''    want_key = (getattr(config, "SPEND_REPORT_KEY", "") or "").strip()
    if want_key:
        got = (request.headers.get("X-Report-Key") or "").strip()
        if got != want_key:
            raise HTTPException(401, "上报密钥不对")''',
    '''    # 这个接口在鉴权白名单里（子机器没有登录态），唯一的门就是这把 key。
    # 所以「没配 key」不能理解成「不校验」——那等于任何人不带凭证
    # 就能往总账里写假记录，预算告警和日限额会全部失真。
    want_key = (getattr(config, "SPEND_REPORT_KEY", "") or "").strip()
    if not want_key:
        raise HTTPException(
            403, "本机没配 SPEND_REPORT_KEY，拒绝接收外部上报。"
                 "要接收多机成本，请在 .env 里设置 SPEND_REPORT_KEY，"
                 "并在子机器上配同样的值。")
    got = (request.headers.get("X-Report-Key") or "").strip()
    if got != want_key:
        raise HTTPException(401, "上报密钥不对")''',
    "上报接口：没配 key 就拒绝")

# ---------- 2. 测试脚本：头名字 ----------
rep(r"D:\deepseek文件区\manju\tools\测多机上报.py",
    'hdr = {"X-Spend-Key": KEY}',
    'hdr = {"X-Report-Key": KEY}',
    "测试脚本头名字改对")

rep(r"D:\deepseek文件区\manju\tools\测多机上报.py",
    '{"X-Spend-Key": "wrong-key"}',
    '{"X-Report-Key": "wrong-key"}',
    "测试脚本错误 key 头也改")

print()
print("共改 %d 处" % n)

import py_compile
for f in (r"D:\deepseek文件区\manju\src\manju\web\server.py",
          r"D:\deepseek文件区\manju\tools\测多机上报.py"):
    try:
        py_compile.compile(f, doraise=True)
        print("  ✅ 编译通过:", Path(f).name)
    except Exception as exc:  # noqa: BLE001
        print("  ❌ 编译失败:", f, exc)
