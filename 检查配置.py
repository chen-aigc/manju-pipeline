# -*- coding: utf-8 -*-
"""漫剧工厂 · 配置检查（改完 Key 立刻知道对不对）。

为什么要单独一个脚本
--------------------
网页设置里**故意不能改密钥** —— 密钥只存在 `.env`，接口从不返回也从不写入。
这是安全设计：一旦开了网页写密钥的口子，同机其他程序、跨站请求、
页面 XSS 都能改你的 Key（现实检查：鉴权默认关着，任何本机进程都是 admin）。

代价是改 Key 要开记事本、改完不知道对不对。这个脚本补上后半截：
    改完 → 跑它 → 立刻知道「哪个 Key 没填 / 哪个失效 / 模型开通了没」

怎么验证而不花钱
----------------
两家都有免费的「列出可用模型」接口：
    DeepSeek      GET {LLM_BASE_URL}/models
    火山方舟       GET {ARK_BASE_URL}/models
这两个调用不计费。

火山方舟的返回里带 `api_supported` 字段，能直接看出：
    images/generations    → 出图模型（Seedream）开通了没
    contents/generations  → 出视频模型（Seedance）开通了没
这比「key 有效」更有用 —— 很多人 key 是对的，但模型没在控制台开通。

安全注意
--------
**这个脚本不打印任何 Key 的内容**，只报「已填 N 位 / 未填」。
连长度都是粗略的，够判断有没有漏填就行。
"""
import json
import os
import sys
import urllib.error
import urllib.request

# 让 src 可导入（便携版和开发版都是 <root>/src/manju）
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(BASE_DIR, "src")
if os.path.isdir(SRC) and SRC not in sys.path:
    sys.path.insert(0, SRC)

OK = "✅"
NO = "❌"
WARN = "⚠️ "
NA = "⚪"     # 可选未填
LINE = "=" * 58


def say(s=""):
    print(s, flush=True)


def sec(title):
    say()
    say("  " + title)
    say("  " + "-" * 56)


def filled(v):
    return bool(v and str(v).strip())


def brief(v):
    """只报有没有填 + 大概长度，不泄漏内容。"""
    if not filled(v):
        return "未填"
    n = len(str(v).strip())
    return "已填（%d 位）" % n


def http_get(url, headers, timeout=15):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read()


def main():
    say()
    say("  " + LINE)
    say("    漫剧工厂 · 配置检查")
    say("  " + LINE)

    # ---------------- 1. .env ----------------
    sec("[1/4] 配置文件")
    env_path = os.path.join(BASE_DIR, ".env")
    tpl_path = os.path.join(BASE_DIR, ".env.example")

    if not os.path.exists(env_path):
        say("  %s 没有 .env" % NO)
        if os.path.exists(tpl_path):
            say("      先双击「配置API.bat」，它会从模板生成一份")
        else:
            say("      这个包不完整（缺 .env.example），重新解压一次")
        return 1

    size = os.path.getsize(env_path)
    say("  %s .env 存在（%d 字节）" % (OK, size))
    if size < 200:
        say("  %s 文件太小了，可能是清空过。建议从 .env.example 重新复制" % WARN)

    # ---------------- 2. 导入配置 ----------------
    sec("[2/4] 密钥填写情况")
    try:
        from manju import config
    except Exception as exc:  # noqa: BLE001
        say("  %s 读不了程序配置：%r" % (NO, exc))
        say("      包可能不完整，或者 src 目录缺失")
        return 1

    keys = [
        ("LLM_API_KEY", getattr(config, "LLM_API_KEY", ""),
         "写剧本（大模型）", True),
        ("ARK_API_KEY", getattr(config, "ARK_API_KEY", ""),
         "出图 / 出视频 / 配音（火山方舟）", True),
        ("VOLC_TTS_TOKEN", getattr(config, "VOLC_TTS_TOKEN", ""),
         "火山语音独立 token（可选，不填用 ARK）", False),
        ("FEISHU_SECRET", getattr(config, "FEISHU_SECRET", ""),
         "飞书通知（可选）", False),
    ]
    need_missing = []
    for name, val, why, required in keys:
        if filled(val):
            say("  %s %-16s %-12s %s" % (OK, name, brief(val), why))
        else:
            mark = NO if required else NA
            tail = " ← 必填" if required else ""
            say("  %s %-16s %-12s %s%s" % (mark, name, "未填", why, tail))
            if required:
                need_missing.append(name)

    # 常见填错：一定查「原始 .env 文本」而不是 config 里的值。
    # 为什么：config._load_env() 会做 .strip().strip('"').strip("'") 清洗，
    # 等值传到这里时引号和空格早就被吃掉了 —— 拿 config 的值检测永远查不出来。
    raw_map = {}
    try:
        with open(env_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                raw_map.setdefault(k.strip(), v)
    except OSError:
        raw_map = {}

    bad_form = []
    for name, val, _why, _req in keys:
        if name not in raw_map:
            continue
        raw = raw_map[name]
        if raw != raw.strip():
            bad_form.append((name, "等号后面/末尾有空格"))
        if raw[:1] in ("'", '"') or raw[-1:] in ("'", '"'):
            bad_form.append((name, ".env 里不用加引号，直接写值就行"))
        if raw.strip() and len(raw.strip()) < 12:
            bad_form.append((name, "值太短，可能没复制完整"))
        # 全角字符也是常见坑（从聊天软件复制过来的）
        if any(ord(c) > 127 for c in raw):
            bad_form.append((name, "含中文/全角字符，Key 只能是英文数字"))
    # 同一个 key 出现两次（改的时候忘了删旧行）
    seen = {}
    try:
        with open(env_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                s = line.strip()
                if s.startswith("#") or "=" not in s:
                    continue
                k = s.split("=", 1)[0].strip()
                seen[k] = seen.get(k, 0) + 1
    except OSError:
        seen = {}
    for name, _v, _w, _r in keys:
        if seen.get(name, 0) > 1:
            bad_form.append((name, "在 .env 里出现了 %d 次，只有最后一行生效"
                             % seen[name]))

    if bad_form:
        say()
        for name, why in bad_form:
            say("  %s %s：%s" % (WARN, name, why))

    # ---------------- 3. 在线校验 ----------------
    sec("[3/4] 在线校验（免费的模型列表接口，不花钱）")

    llm_ok = None
    if filled(getattr(config, "LLM_API_KEY", "")):
        base = (getattr(config, "LLM_BASE_URL", "") or
                "https://api.deepseek.com").rstrip("/")
        try:
            st, body = http_get(base + "/models",
                                {"Authorization":
                                 "Bearer " + config.LLM_API_KEY})
            data = json.loads(body or b"{}")
            n = len(data.get("data") or [])
            say("  %s 大模型  %s" % (OK, base))
            say("        key 有效，可见模型 %d 个" % n)
            llm_ok = True
        except urllib.error.HTTPError as exc:
            llm_ok = False
            if exc.code in (401, 403):
                say("  %s 大模型  %s → HTTP %d（key 无效或权限不足）"
                    % (NO, base, exc.code))
            elif exc.code == 404:
                say("  %s 大模型  %s → HTTP 404（base_url 可能写错了）"
                    % (WARN, base))
            else:
                say("  %s 大模型  %s → HTTP %d" % (WARN, base, exc.code))
        except Exception as exc:  # noqa: BLE001
            llm_ok = False
            say("  %s 大模型  连不上（网络/代理？）：%s" % (WARN, str(exc)[:70]))
    else:
        say("  %s 大模型  跳过（没填 key）" % NA)

    ark_ok = None
    ark_models = []
    if filled(getattr(config, "ARK_API_KEY", "")):
        ark = (getattr(config, "ARK_BASE_URL", "") or
               "https://ark.cn-beijing.volces.com/api/v3").rstrip("/")
        try:
            st, body = http_get(ark + "/models",
                                {"Authorization":
                                 "Bearer " + config.ARK_API_KEY})
            data = json.loads(body or b"{}")
            ark_models = data.get("data") or data.get("models") or []
            say("  %s 火山方舟  %s" % (OK, ark))
            say("        key 有效，可见模型 %d 个" % len(ark_models))
            ark_ok = True
        except urllib.error.HTTPError as exc:
            ark_ok = False
            if exc.code in (401, 403):
                say("  %s 火山方舟  → HTTP %d（key 无效）" % (NO, exc.code))
            else:
                say("  %s 火山方舟  → HTTP %d" % (WARN, exc.code))
        except Exception as exc:  # noqa: BLE001
            ark_ok = False
            say("  %s 火山方舟  连不上：%s" % (WARN, str(exc)[:70]))
    else:
        say("  %s 火山方舟  跳过（没填 key）" % NA)

    # 从模型列表里判断「出图/出视频开通了没」
    def has_cap(needle):
        for m in ark_models:
            sup = (m.get("api_supported") or {})
            for k, v in sup.items():
                if v and needle in k:
                    return m.get("id") or m.get("name") or "?"
        return None

    if ark_ok:
        img_model = has_cap("images/generations")
        vid_model = has_cap("contents/generations")
        chat_model = has_cap("chat/completions")
        say()
        say("  能力开通情况（火山方舟控制台「开通管理」）：")
        say("    %s 出图   Seedream %s" % (OK if img_model else NO,
                                         img_model or "未开通"))
        say("    %s 出视频 Seedance %s" % (OK if vid_model else NO,
                                         vid_model or "未开通"))
        say("    %s 文本   %s" % (OK if chat_model else NA,
                                 chat_model or "（不影响出图，可不看）"))
        if not img_model:
            say("       ← 出图用不了，去控制台开通 Seedream")
        if not vid_model:
            say("       ← 出视频用不了，能出图但做不了动态（不影响出成片）")

        # 配置里指定的模型名在不在列表里
        want = []
        for attr, label in (("DOUBAO_IMAGE_MODEL", "出图模型"),
                            ("JIMENG_MODEL", "视频模型")):
            val = getattr(config, attr, "")
            if filled(val):
                want.append((attr, label, str(val).strip()))
        if want and ark_models:
            ids = {(m.get("id") or "") for m in ark_models}
            say()
            say("  配置里指定的模型是否在账号可见范围内：")
            for attr, label, val in want:
                hit = val in ids
                say("    %s %-14s %s" % (OK if hit else WARN, label, val))
                if not hit:
                    say("         该账号看不到这个模型名，检查 .env 里 %s 是否写错"
                        % attr)

    # ---------------- 4. 结论 ----------------
    sec("[4/4] 结论")
    if need_missing:
        say("  %s 还缺必填项：%s" % (NO, "、".join(need_missing)))
        say("      双击「配置API.bat」补上，然后重新跑这个检查")
        return 1
    if llm_ok is False and ark_ok is False:
        say("  %s 两个 key 都校验失败 —— 检查是不是复制错了" % NO)
        return 1
    if llm_ok is False:
        say("  %s 大模型 key 有问题（写剧本会失败）" % WARN)
        return 1
    if ark_ok is False:
        say("  %s 火山方舟 key 有问题（出图/出视频会失败）" % WARN)
        return 1

    say("  %s 配置可用" % OK)
    say()
    say("  下一步：")
    say("    1. 双击「启动.bat」")
    say("    2. 浏览器打开后，先跑一个「空跑」任务（全程 0 元）验证链路")
    say("    3. 空跑通了再跑真实任务")
    say()
    say("  想省钱：出图可以先只用出图（¥0.20/张），视频最贵（¥4/4秒）。")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        say("\n  已取消")
        sys.exit(1)
