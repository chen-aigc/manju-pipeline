# -*- coding: utf-8 -*-
"""同步 D2/D3/D4 的文档状态（如实标注：哪些真修完、哪些只备好方案）。"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")


def defects():
    p = R / "docs/缺陷清单.md"
    t = p.read_text(encoding="utf-8")
    t = t.replace("### D2 · AI API Key 明文存 MySQL",
                  "### D2 · AI API Key 明文存 MySQL ✅ 已修（2026-12-06）")
    t = t.replace("工时：3~4 小时（要处理已有密文的迁移）",
                  "工时：3~4 小时（要处理已有密文的迁移）\n"
                  "**已修**：不再存库 —— Key 只写 `.env`（0600），后台改 Key 直接改写 .env；\n"
                  "启动时自动把历史 `sys_config.ai_api_key` 迁到 .env 并删除该行。\n"
                  "不引加密库的理由：根密钥最终还得落文件，加密存库只是多一层依赖和迁移风险。")
    t = t.replace("### D3 · 业务站是 HTTP，Cookie 没有 Secure",
                  "### D3 · 业务站是 HTTP，Cookie 没有 Secure ⚠️ 代码与配置已备（需域名+证书）")
    t = t.replace("工时：2 小时（服务器侧）+ 重新打包 App",
                  "工时：2 小时（服务器侧）+ 重新打包 App\n"
                  "**已备**：`deploy/nginx-https.conf.example`（443 + 301 跳转 + HSTS + 安全头\n"
                  "+ access_log + /metrics 仅本机）；代码侧 `COOKIE_SECURE=1` 开关已加（默认 0，\n"
                  "因为现在还是 HTTP，开了会登录不上）。**服务器上仍需申请证书并启用**。")
    t = t.replace("### D4 · MySQL 5.7 已 EOL（无安全补丁）",
                  "### D4 · MySQL 5.7 已 EOL（无安全补丁） ⚠️ 方案与预检已备（需停机窗口）")
    t = t.replace("工时：2~3 小时（含回滚预案）",
                  "工时：2~3 小时（含回滚预案）\n"
                  "**已备**：`docs/MySQL升级8.0.md`（预检 → 升级 → 验证 → 回滚 全流程）\n"
                  "+ `deploy/check_mysql_upgrade.sh`（版本/认证插件/字符集/保留字/驱动版本/备份 六项只读预检）。\n"
                  "**升级必须在服务器上人工执行**，AI 无法代劳。")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 缺陷清单：D2 已修、D3/D4 标为「材料已备」")


def security():
    p = R / "docs/安全说明.md"
    t = p.read_text(encoding="utf-8")
    if "Key 只存 .env" in t:
        print("  - 安全说明 已更新")
        return
    t = t.replace("| **`INIT_ADMIN_PASSWORD` 有默认值**",
                  "| **AI API Key 存储** | ~~明文存 MySQL~~ → **已修**：只存 `.env`(0600)，启动时自动迁移 | — | 已解决 |\n"
                  "| **`INIT_ADMIN_PASSWORD` 有默认值**", 1)
    old_risk = "| **业务站是 HTTP** | 未上 HTTPS | 登录密码明文过公网 | 绑域名后接 Let's Encrypt；安卓 App 需重新打包 |"
    new_risk = ("| **业务站是 HTTP** | 代码与 nginx 模板已备（D3），**服务器尚未启用** | 登录密码明文过公网 | "
                "按 `deploy/nginx-https.conf.example` 上证书；随后 `.env` 设 `COOKIE_SECURE=1` |")
    t = t.replace(old_risk, new_risk)
    t = t.replace("| **MySQL 5.7 已 EOL** | 仍在用 | 无官方安全补丁 | 升级 8.0（先在测试环境跑 22 条用例） |",
                  "| **MySQL 5.7 已 EOL** | 升级方案与预检脚本已备（D4），**待停机窗口执行** | 无官方安全补丁 | "
                  "按 `docs/MySQL升级8.0.md` 升级 |")
    # AI 章节补一句存储位置
    t = t.replace("**单次日志上限 6000 字符**",
                  "**模型 Key 的存储**：只在 `.env`（0600），不进数据库、不进备份；"
                  "后台改 Key 会重写 .env 而非写库。\n\n**单次日志上限 6000 字符**", 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 安全说明：Key 存储与 D3/D4 现状已更新")


def ops_manual():
    p = R / "docs/运维手册.md"
    t = p.read_text(encoding="utf-8")
    if "上 HTTPS" in t:
        print("  - 运维手册 已更新")
        return
    section = """
---

## 八、上 HTTPS（D3，需要域名 + 证书）

```bash
# 1. 申请证书（或用宝塔面板「SSL」一键申请）
certbot certonly --nginx -d your-domain.com

# 2. 贴配置：deploy/nginx-https.conf.example
#    80 那段做 301 跳转；443 那段是真正站点（含 HSTS / 安全头 / access_log）
nginx -t && nginx -s reload

# 3. 让 Cookie 带 Secure 标记（否则等于没上 HTTPS 的一半）
#    /www/wwwroot/.env 里加：
#    COOKIE_SECURE=1
systemctl restart it-monitor

# 4. 验证
curl -sI http://your-domain.com | grep -i location   # 应 301 → https
curl -sI https://your-domain.com | grep -i strict    # 应有 HSTS
```

**安卓 App 注意**：Android 9+ 默认禁止明文 HTTP，App 里的地址要改成 `https://` 并重新打包，
否则会白屏（见 `docs/安卓App-Android15修复记录.md`）。

## 九、升级 MySQL 8.0（D4）

见 **`docs/MySQL升级8.0.md`**（完整流程 + 回滚方案）。
升级前先跑只读预检：

```bash
bash deploy/check_mysql_upgrade.sh
```

它会检查：版本、用户认证插件（8.0 默认 `caching_sha2_password`）、
表排序规则、会踩保留字的列名、PyMySQL 版本、备份是否就绪。
"""
    t = t.rstrip("\n") + "\n" + section
    p.write_text(t, encoding="utf-8")
    print("  ✅ 运维手册：加「上 HTTPS」与「升级 MySQL 8.0」两节")


def file_guide():
    p = R / "docs/文件说明.md"
    t = p.read_text(encoding="utf-8")
    if "nginx-https.conf.example" in t:
        print("  - 文件说明 已更新")
        return
    t = t.replace("| `deploy/proxy_params.conf` | 反代公共参数（Host / X-Real-IP / X-Forwarded-For） | 影响 CSRF 同源校验，改之前先看 `app.py` 的 Origin 校验 |",
                  "| `deploy/proxy_params.conf` | 反代公共参数（Host / X-Real-IP / X-Forwarded-For） | 影响 CSRF 同源校验，改之前先看 `app.py` 的 Origin 校验 |\n"
                  "| `deploy/nginx-https.conf.example` | **HTTPS 站点模板**：443 + 301 跳转 + HSTS + 安全头 + access_log + /metrics 仅本机 | 上 HTTPS 时贴进现有 server{}，路径按实际改 |\n"
                  "| `deploy/check_mysql_upgrade.sh` | **MySQL 8.0 升级前只读预检**（版本/认证插件/字符集/保留字/驱动/备份） | 改库之前先跑 |", 1)
    t = t.replace("| `docs/运维手册.md` | **本目录**：日常操作、故障排查、发布回滚 |",
                  "| `docs/MySQL升级8.0.md` | **本目录**：5.7 → 8.0 全流程（预检/升级/验证/回滚） |\n"
                  "| `docs/运维手册.md` | **本目录**：日常操作、故障排查、发布回滚、上 HTTPS |", 1)
    t = t.replace("| `ai_service.py` | 177 |",
                  "| `ai_service.py` | 177 |")
    # AI Key 存储说明
    t = t.replace("| `SECRET_KEY` → `.flask_secret` |",
                  "| `AI_API_KEY`（.env） | 模型 Key 只存 .env(0600)，不进数据库；后台改 Key 会重写 .env |\n| `SECRET_KEY` → `.flask_secret` |", 1)
    p.write_text(t, encoding="utf-8")
    print("  ✅ 文件说明：补 nginx/https、MySQL 预检脚本、升级手册")


def evaluation():
    p = R / "docs/水平评估.md"
    t = p.read_text(encoding="utf-8")
    if "7.5 / 10" in t:
        print("  - 水平评估 已更新")
        return
    t = t.replace("| 安全 | **6.5 / 10** | 9 项措施（含**初始密码随机化 + 强制改密**）；仍是 HTTP、Key 明文两个硬伤 |",
                  "| 安全 | **7.5 / 10** | 10 项措施（初始密码随机化+强制改密、**Key 只存 .env**）；剩 HTTP 未启用、MySQL EOL（均已备好方案） |")
    t = t.replace("**综合：7.3 / 10**", "**综合：7.5 / 10**")
    p.write_text(t, encoding="utf-8")
    print("  ✅ 水平评估：安全 6.5→7.5，综合 7.3→7.5")


def main():
    defects()
    security()
    ops_manual()
    file_guide()
    evaluation()
    return 0


if __name__ == "__main__":
    sys.exit(main())
