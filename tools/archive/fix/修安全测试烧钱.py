# -*- coding: utf-8 -*-
"""修安全测试的杀伤性 bug：它会真的创建并执行生产任务。

事故：
    test_authz 里为了测「operator 能不能提交任务」，用 operator token 真的
    POST 了 /api/jobs。operator 有权限，任务被创建并**真的执行**——
    默认 target_shots=40，一集 40 张豆包出图 = 真金白银。

    今天跑了 6 次安全测试，生成了 6 个「X 第1集」任务，
    其中 48 张图成功出片，烧掉约 ¥9.6，把火山账户跑欠费了。

修法（双保险）：
    1. 所有创建任务的 payload 加 "target_shots": 1
       —— 就算漏了取消，最多只出 1 张图（¥0.2），不会跑满 40 镜
    2. 创建成功后**立即取消**任务
       —— 不靠人记得清，脚本自己负责清干净

    这两个都要有：光加 target_shots 任务还是会跑；
    光取消有可能在取消生效前就已经出了一张图。
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

P = Path(r"D:\deepseek文件区\manju\tools\安全测试.py")
t = P.read_text(encoding="utf-8")

# ---------- 1. 加一个「提交并立刻取消」的辅助函数 ----------
HELPER = '''

def submit_and_cancel(payload, token):
    """提交一个任务，然后**立刻取消**。

    为什么需要这个：
        安全测试要验证「这个角色有没有权限提交任务」，
        但请求一旦成功，任务就真的会跑——默认 40 镜豆包出图，是真金白银。
        之前没做清理，跑几次测试就把火山账户跑欠费了。

        所以：payload 里强制 target_shots=1（最多 1 张图），
        拿到 job_id 后立即 cancel。
    """
    p = dict(payload)
    p.setdefault("target_shots", 1)
    st, body = http("POST", "/api/jobs", p, token, raw_path=True)
    if st == 200:
        try:
            jid = json.loads(body).get("id") or ""
        except Exception:  # noqa: BLE001
            jid = ""
        if jid:
            http("POST", "/api/jobs/%s/cancel" % jid, None, token,
                 raw_path=True)
    return st, body

'''

# 插在 http() 和 record() 之后（record 定义之后）
anchor = 'def ensure_auth_on(tok_admin):'
if anchor not in t:
    print("❌ 找不到插入点")
    sys.exit(1)
if "def submit_and_cancel" not in t:
    t = t.replace(anchor, HELPER.lstrip("\n") + anchor, 1)
    print("✅ 已加 submit_and_cancel()")
else:
    print("  已有 submit_and_cancel()")

# ---------- 2. 替换所有直接创建任务的地方 ----------
replacements = [
    # 越权测试（元凶）
    ('        st_v, _ = http(method, path, data, tok_view, raw_path=True)',
     '        if path == "/api/jobs":\n'
     '            # 提交任务这条要真发请求才能测出权限，但成功后必须立刻取消\n'
     '            st_v, _ = submit_and_cancel(data, tok_view)\n'
     '        else:\n'
     '            st_v, _ = http(method, path, data, tok_view, raw_path=True)'),
    ('        st_o, _ = http(method, path, data, tok_op, raw_path=True)',
     '        if path == "/api/jobs":\n'
     '            st_o, _ = submit_and_cancel(data, tok_op)\n'
     '        else:\n'
     '            st_o, _ = http(method, path, data, tok_op, raw_path=True)'),
    # 命令注入
    ('        st, body = http("POST", "/api/jobs",\n'
     '                        {"project": c, "chapter": 1}, tok, raw_path=True)',
     '        st, body = submit_and_cancel(\n'
     '            {"project": c, "chapter": 1}, tok)'),
    # 类型混淆
    ('        st, body = http("POST", "/api/jobs", d, tok, raw_path=True)',
     '        st, body = submit_and_cancel(d, tok)'),
    # 超长项目名
    ('    st, body = http("POST", "/api/jobs", big, tok, raw_path=True, timeout=30)',
     '    st, body = submit_and_cancel(big, tok)'),
    # JSON 炸弹
    ('    st, body = http("POST", "/api/jobs", deep, tok, raw_path=True, timeout=30)',
     '    st, body = submit_and_cancel(deep, tok)'),
]

n = 0
for old, new in replacements:
    if old in t:
        t = t.replace(old, new, 1)
        n += 1
        print("  ✅ 替换一处")
    else:
        print("  ⚠️ 没匹配到: %r" % old[:60].replace("\n", "\\n"))

P.write_text(t, encoding="utf-8")
print()
print("共替换 %d 处" % n)
print("文件: %d 行" % (t.count("\n") + 1))

# ---------- 3. 检查还有没有漏的 ----------
left = []
for i, ln in enumerate(t.split("\n")):
    if '"/api/jobs"' in ln and 'submit_and_cancel' not in ln \
            and 'POST' in ln and 'def ' not in ln:
        left.append((i + 1, ln.strip()))
if left:
    print()
    print("⚠️ 可能还有没改的:")
    for ln_no, s in left:
        print("   %d: %s" % (ln_no, s[:80]))
else:
    print()
    print("✅ 没有遗漏的创建任务调用")
