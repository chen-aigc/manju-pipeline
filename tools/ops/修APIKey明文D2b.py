# -*- coding: utf-8 -*-
"""D2 重跑（上次锚点没对上，整段没写入）。

修正：`if data.get("api_key")` 后面那行是 `_cfg_set("ai_api_key", ...)`，
      但缩进是 8 空格、引号形式与我上次写的不一致 → 按实际内容重写锚点。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

OLD_AI_SETTINGS = '''def ai_settings():
    """优先级：数据库配置 > 环境变量 > 内置默认值。"""
    return {
        "enabled": _cfg_get("ai_enabled", env("AI_ENABLED", "0")) == "1",
        "base_url": _cfg_get("ai_base_url", env("AI_BASE_URL", ai_service.DEFAULT_BASE_URL)),
        "model": _cfg_get("ai_model", env("AI_MODEL", ai_service.DEFAULT_MODEL)),
        "api_key": _cfg_get("ai_api_key", env("AI_API_KEY", "")),
    }'''

NEW_AI_SETTINGS = '''def _env_file_path():
    return os.path.join(BASE_DIR, ".env")


def save_ai_api_key(value):
    """把模型 Key 写进 .env（0600）。

    为什么写文件而不是写数据库：
        写库 = 明文躺在数据库和备份里，拖库即泄露；
        写 .env 则和「数据库密码」同一个信任边界，且不用引入加密依赖。
    """
    value = (value or "").strip()
    os.environ["AI_API_KEY"] = value

    path = _env_file_path()
    lines = []
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            lines = f.read().splitlines()

    hit = False
    for i, line in enumerate(lines):
        if line.strip().startswith("AI_API_KEY="):
            lines[i] = "AI_API_KEY=" + value
            hit = True
    if not hit:
        lines.append("AI_API_KEY=" + value)

    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write("\\n".join(lines) + "\\n")
    try:
        os.chmod(tmp, 0o600)
    except OSError:
        pass
    os.replace(tmp, path)
    log.info("AI API Key 已写入 .env（权限 0600，不进数据库）")


def migrate_ai_key_from_db():
    """历史明文 Key：从 sys_config 迁到 .env，然后删掉库中那一行。"""
    try:
        legacy = _cfg_raw("ai_api_key")
    except Exception as exc:  # noqa: BLE001
        log.warning("检查历史 AI Key 失败（跳过迁移）：%s", exc)
        return False
    if not legacy:
        return False
    save_ai_api_key(legacy)
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM sys_config WHERE config_key = 'ai_api_key'")
        conn.commit()
    finally:
        conn.close()
    log.warning("已把数据库里的 AI Key 迁到 .env 并删除库中明文（安全整改 D2）")
    return True


def ai_settings():
    """优先级：.env 的 AI_API_KEY > 历史库值（迁移前的兜底）；其它项仍库优先。"""
    key = env("AI_API_KEY", "") or _cfg_get("ai_api_key", "")
    return {
        "enabled": _cfg_get("ai_enabled", env("AI_ENABLED", "0")) == "1",
        "base_url": _cfg_get("ai_base_url", env("AI_BASE_URL", ai_service.DEFAULT_BASE_URL)),
        "model": _cfg_get("ai_model", env("AI_MODEL", ai_service.DEFAULT_MODEL)),
        "api_key": key,
    }'''

OLD_SAVE = '''    if data.get("api_key"):
        _cfg_set("ai_api_key", str(data["api_key"]).strip())'''

NEW_SAVE = '''    if data.get("api_key"):
        # 只写 .env，不再写数据库（安全整改 D2）
        save_ai_api_key(str(data["api_key"]))'''

OLD_MAIN = '''if __name__ == "__main__":
    ensure_schema()'''
NEW_MAIN = '''if __name__ == "__main__":
    ensure_schema()
    migrate_ai_key_from_db()      # 历史明文 Key 迁到 .env（D2）'''


def main():
    t = APP.read_text(encoding="utf-8")
    if "save_ai_api_key" in t:
        print("  - 已改过，跳过")
        return 0
    for old, new, label in [
        (OLD_AI_SETTINGS, NEW_AI_SETTINGS, "ai_settings + 保存/迁移函数"),
        (OLD_SAVE, NEW_SAVE, "后台保存 Key 改为写 .env"),
        (OLD_MAIN, NEW_MAIN, "启动时迁移历史明文 Key"),
    ]:
        if t.count(old) != 1:
            print("  ⚠️ 锚点不匹配（%s）：%d 次" % (label, t.count(old)))
            continue
        t = t.replace(old, new, 1)
        print("  ✅ %s" % label)
    APP.write_text(t, encoding="utf-8")
    print("     app.py %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
