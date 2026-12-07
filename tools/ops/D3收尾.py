# -*- coding: utf-8 -*-
"""D3 收尾：HTTPS 已上线（含安全头），更新文档与评估。

实测证据（2026-12-07 02:00）：
    https://chen-itops.cn/          → strict-transport-security + referrer-policy
    https://chen-itops.cn/health    → 同上
    https://chen-itops.cn/login.html→ 同上
    http://chen-itops.cn            → 301 + Location + HSTS

关键坑（必须写进文档，否则以后宝塔一改就丢）：
    nginx 的 add_header 不继承：location 或 if 作用域里只要有 add_header，
    外层的全部失效 → 安全头必须在每个作用域里重复一遍。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D3 · 业务站是 HTTP，Cookie 没有 Secure 🚧 域名已就绪，待申请证书（2026-12-07）",
                  "### D3 · 业务站是 HTTP，Cookie 没有 Secure ✅ 已修（2026-12-07）")
    t = t.replace("只差申请证书。",
                  "只差申请证书。\n"
                  "**已修（2026-12-07 02:00）**：宝塔申请 Let's Encrypt（chen-itops.cn + www），\n"
                  "强制 HTTPS（301）+ HSTS + X-Content-Type-Options + X-Frame-Options + Referrer-Policy 全部生效；\n"
                  "`/metrics` 只允许 127.0.0.1（公网 403）；探针已改走 `https://chen-itops.cn` 上报成功。\n"
                  "踩坑：nginx 的 `add_header` 不继承 —— location/if 里只要有 add_header，外层全失效，\n"
                  "所以安全头必须在每个作用域重复。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D3 标记已修")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "add_header 不继承" in t:
        print("  - 运维手册已有该坑记录")
        return
    section = """
---

## 十三、HTTPS 上线实录（D3，2026-12-07）

### 做了什么

```
宝塔 → 网站 → SSL → Let's Encrypt（chen-itops.cn + www.chen-itops.cn，文件验证）
→ 部署 → 强制 HTTPS
→ 反代配置文件里加安全头 → .env 设 COOKIE_SECURE=1 → 重启服务
```

### 关键坑：nginx 的 add_header 不继承

```
在 server{} 里写 add_header 没用 —— 只要反向代理的 location 里有 add_header
（宝塔生成的反代配置里默认就有 X-Cache / Cache-Control），
server 级的 add_header 就**全部失效**。

更狠的是 if 块：`if (...) { add_header ...; }` 是一个独立作用域，
进去之后连 location 里的 add_header 也失效。

结论：安全头必须在**每个含 add_header 的作用域里重复一遍**
      （server / location / 两个 if 分支，共 4 处）。
      或者用 headers-more 模块的 more_set_headers（覆盖式，一次搞定）。
```

### 宝塔的坑：反代配置会被重生成

```
在宝塔里点「反向代理 → 编辑」改端口/缓存等设置，宝塔会按模板**重新生成**
/www/server/panel/vhost/nginx/proxy/<站点>/*.conf，
手工加的安全头会丢 → 改完记得把安全头再贴一次。
```

### 验收命令

```bash
# 四条都要能看到 strict-transport-security
curl -sI -A "Mozilla/5.0" https://chen-itops.cn/           | grep -i strict
curl -sI -A "Mozilla/5.0" https://chen-itops.cn/health     | grep -i strict
curl -sI -A "Mozilla/5.0" https://chen-itops.cn/login.html | grep -i strict
curl -sI -A "Mozilla/5.0" http://chen-itops.cn             | grep -iE "^HTTP|location|strict"

# 指标只允许本机
curl -s -o /dev/null -w "公网 %{http_code}\\n" -A "Mozilla/5.0" https://chen-itops.cn/metrics  # 403
curl -s -o /dev/null -w "本机 %{http_code}\\n" http://127.0.0.1:5000/metrics                  # 200

# Cookie 是否带 Secure（浏览器 F12 → Application → Cookies → 看 Secure 列打勾）
```

### 上线后受影响的客户端

```
内网探针   agent.json 的 server 改为 https://chen-itops.cn（已验证上报成功）
安卓 App   需把地址改成 https://chen-itops.cn 并重新打包（Android 9+ 禁明文）
curl 验证  必须带 -A "Mozilla/5.0"，否则被 UA 黑名单 403（2026-10-31 那个坑）
```
"""
    t = t.rstrip("\n") + "\n" + section
    p.write_text(t, encoding="utf-8")
    print("  ✅ 运维手册：加「HTTPS 上线实录 + add_header 继承坑」")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("| 安全 | **8 / 10** | 11 项（初始密码随机化+强制改密、Key 只存 .env、**系统安全补丁已打**）；剩 HTTPS 未启用、MySQL 8.0 未升级 |",
                  "| 安全 | **9 / 10** | 12 项（初始密码随机化+强制改密、Key 只存 .env、系统补丁、**全站 HTTPS+HSTS+安全头**）；只剩 MySQL 8.0 未升 |")
    t = t.replace("**综合：8.0 / 10**", "**综合：8.3 / 10**")
    t = t.replace("（2026-12-07：单测 76 条 + CI + 指标自监控 + 告警兜底/冷却 + 默认密码/Key 整改 + 巡检锁/连接复用 + 系统安全补丁后）",
                  "（2026-12-07：单测 76 条 + CI + 指标自监控 + 告警兜底/冷却 + 默认密码/Key 整改 + 巡检锁/连接复用 + 系统补丁 + 全站 HTTPS 后）")
    t = t.replace("| **业务站是 HTTP** | 代码与 nginx 模板已备（D3），**服务器尚未启用** | 登录密码明文过公网 | 按 `deploy/nginx-https.conf.example` 上证书；随后 `.env` 设 `COOKIE_SECURE=1` |",
                  "| ~~业务站是 HTTP~~ | **已修（2026-12-07）**：全站 HTTPS + HSTS + 安全响应头，/metrics 仅本机 | — | 已解决 |")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：安全 8→9，综合 8.0→8.3")


def template_note():
    p = R / "deploy/nginx-https.conf.example"
    t = p.read_text(encoding="utf-8")
    if "add_header 不继承" in t:
        print("  - 模板已有该说明")
        return
    head = t.split("=" * 60)[0]
    note = """#
# ⚠️ 重要：nginx 的 add_header 不继承
#   如果 server 里已经有反向代理的 location（宝塔生成的反代配置默认带 add_header），
#   那么 server 级（下面这段）的 add_header 会全部失效。
#   解决：把安全头在 location 和每个 if 作用域里各重复一遍，
#        或者用 headers-more 模块的 more_set_headers（覆盖式，一次生效）。
#   本次上线（chen-itops.cn）就是踩了这个坑，详见 docs/运维手册.md 第十三节。
"""
    t = t.replace("# ==========================================================================\n", note + "# ==========================================================================\n", 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ nginx 模板：补 add_header 继承坑说明")


def main():
    defects()
    ops_manual()
    evaluation()
    template_note()
    return 0


if __name__ == "__main__":
    sys.exit(main())
