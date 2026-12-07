# -*- coding: utf-8 -*-
"""D3 准备：把域名实际信息写进运维手册与 nginx 模板。

已实测确认（2026-12-07）：
    chen-itops.cn / www.chen-itops.cn → A 记录 47.95.149.111
    http 访问返回 200（nginx + 我们的页面）→ 域名已绑定站点、备案可用
    https 访问 connection refused → 443 还没配，正是 D3 要补的
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def template():
    p = R / "deploy/nginx-https.conf.example"
    t = p.read_text(encoding="utf-8")
    t = t.replace("your-domain.com", "chen-itops.cn")
    t = t.replace("# 前置：\n#   certbot certonly --nginx -d chen-itops.cn     # 或用宝塔面板申请",
                  "# 前置：\n#   certbot certonly --nginx -d chen-itops.cn -d www.chen-itops.cn\n"
                  "#   或者更省事：宝塔 → 网站 → 设置 → SSL → Let's Encrypt（会自己写证书路径）")
    # 加宝塔说明
    if "宝塔" not in t.split("前置")[0]:
        t = t.replace("# 用法：把下面两段贴进你现有的 nginx 站点配置（宝塔：网站 → 配置文件）",
                      "# 用法：把下面两段贴进你现有的 nginx 站点配置（宝塔：网站 → 设置 → 配置文件）\n"
                      "#     如果用了宝塔「SSL → Let's Encrypt」自动申请，宝塔会自己加 443 段，\n"
                      "#     那就只用把下面的「安全响应头 / client_max_body_size / access_log」三块贴进去。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ nginx 模板：域名换成 chen-itops.cn + 宝塔申请说明")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "chen-itops.cn" in t:
        print("  - 运维手册已有域名")
        return
    t = t.replace("certbot certonly --nginx -d your-domain.com",
                  "certbot certonly --nginx -d chen-itops.cn -d www.chen-itops.cn")
    t = t.replace("curl -sI http://your-domain.com | grep -i location   # 应 301 → https",
                  "curl -sI http://chen-itops.cn | grep -i location   # 应 301 → https")
    t = t.replace("curl -sI https://your-domain.com | grep -i strict    # 应有 HSTS",
                  "curl -sI https://chen-itops.cn | grep -i strict    # 应有 HSTS")
    section = """

### 本机现状（2026-12-07 实测）

```
域名      chen-itops.cn（到期 2027-10-29）
解析      chen-itops.cn / www → 47.95.149.111   ✅ 已就绪
80 端口   HTTP 200，nginx 返回我们的页面        ✅ 可用
443 端口  connection refused                     ❌ 未配置 = D3 要补的
```

**用宝塔做（最省事）**：

```
1. 宝塔 → 网站 → 点站点 → 设置 → SSL
2. 选「Let's Encrypt」→ 勾上 chen-itops.cn 和 www.chen-itops.cn → 申请
   （前提：80 端口可访问，已验证可用）
3. 申请成功后打开「强制 HTTPS」
4. 打开站点的「配置文件」，把这三块补进去（宝塔默认没有）：
   add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
   add_header X-Content-Type-Options "nosniff" always;
   add_header X-Frame-Options "SAMEORIGIN" always;
   client_max_body_size 2m;
   access_log /www/wwwlogs/it-monitor.access.log;
5. 保存 → 宝塔会自动 nginx -t + reload
6. 服务器上：echo 'COOKIE_SECURE=1' >> /www/wwwroot/.env && systemctl restart it-monitor
7. 验证：curl -sI https://chen-itops.cn | head -20
```

**改完这些会受影响的地方（重要）**：

```
· 安卓 App：里面写的是 http://47.95.149.111，强制 HTTPS 可能仍可用（IP 不匹配 server_name），
  但 Android 9+ 对明文 HTTP 的限制迟早会挡 → 建议改成 https://chen-itops.cn 并重新打包
· 内网探针 agent.json 的 server 改成 https://chen-itops.cn（token 走 TLS，比明文好）
· 域名到期 2027-10-29，记得续费；证书续期宝塔默认自动
```
"""
    anchor = "**安卓 App 注意**：Android 9+ 默认禁止明文 HTTP"
    if anchor in t:
        t = t.replace(anchor, section.strip() + "\n\n" + anchor, 1)
        p.write_text(t, encoding="utf-8")
        print("  ✅ 运维手册：补「本机现状 + 宝塔操作步骤」")
    else:
        p.write_text(t.rstrip("\n") + "\n" + section, encoding="utf-8")
        print("  ✅ 运维手册：追加 HTTPS 章节")


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D3 · 业务站是 HTTP，Cookie 没有 Secure ⚠️ 代码与配置已备（需域名+证书）",
                  "### D3 · 业务站是 HTTP，Cookie 没有 Secure 🚧 域名已就绪，待申请证书（2026-12-07）")
    t = t.replace("**服务器上仍需申请证书并启用**。",
                  "**服务器上仍需申请证书并启用**。\n"
                  "2026-12-07 实测：`chen-itops.cn` 与 `www` 已解析到 47.95.149.111，\n"
                  "HTTP 返回 200（备案可用），443 仍是 connection refused —— 只差申请证书。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D3 标记为「域名就绪，待证书」")


def main():
    template()
    ops_manual()
    defects()
    return 0


if __name__ == "__main__":
    sys.exit(main())
