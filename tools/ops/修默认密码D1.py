# -*- coding: utf-8 -*-
"""D1：消灭默认管理员密码 admin123（云上部署最严重的缺陷）。

现状：
    get_admin_password_hash() 里 env("INIT_ADMIN_PASSWORD", "admin123")
    —— 忘配就是弱口令，且没有任何「首次必须改密」的拦截。

改法：
    1. 有 INIT_ADMIN_PASSWORD → 用它（部署脚本/编排系统注入，推荐）
    2. 没有 → 生成 16 位随机密码，写到 .admin_password（0600），
       并打一条 ERROR 级日志（只在首次初始化时出现一次）
    3. 无论哪种来源，首次创建 admin_pwd 时都把 must_change 置 1；
       首次登录后除「改密/登出/健康检查/指标」外的接口全部 403，
       直到用户改完密码
    4. change_password 成功后 must_change 置 0

    兼容老部署：sys_config 里没有 must_change 视为 0（不锁死现有系统）；
    历史默认 admin123 的部署，升级后第一次登录仍能用旧密码，
    只是建议尽快改密（缺陷清单里会写明）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

OLD_HASH = '''def get_admin_password_hash():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT config_value FROM sys_config WHERE config_key = 'admin_pwd'")
            row = cur.fetchone()
            if row:
                return row[0]
            hashed = generate_password_hash(env("INIT_ADMIN_PASSWORD", "admin123"))
            cur.execute(
                "INSERT INTO sys_config (config_key, config_value) VALUES ('admin_pwd', %s)",
                (hashed,),
            )
'''

NEW_HASH = '''def _generate_initial_password():
    """生成初始管理员密码并落盘。

    为什么不写死任何默认值：
        写死 = 全世界都知道这个后台的初始密码。宁可生成一个随机串让人去文件里拿。
    """
    return secrets.token_urlsafe(12)      # 约 16 字符，够强且可手输


def _write_password_file(pwd):
    """把初始密码写到 0600 文件（只有服务用户能读），并在日志里提示位置。"""
    path = os.path.join(BASE_DIR, ".admin_password")
    try:
        with open(path, "w", encoding="utf-8") as f:
            f.write(pwd + "\\n")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass          # Windows 上 chmod 语义有限，失败不致命
        log.warning("已生成初始管理员密码，写入 %s（权限 0600，登录后请立即修改）", path)
    except OSError as exc:
        log.error("初始管理员密码保存失败（请手工设置 INIT_ADMIN_PASSWORD）：%s", exc)


def _cfg_raw(key):
    """读配置原始值，不存在返回 None（区别于 _cfg_get 的默认值语义）。"""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT config_value FROM sys_config WHERE config_key=%s", (key,))
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        conn.close()


def get_admin_password_hash():
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute("SELECT config_value FROM sys_config WHERE config_key = 'admin_pwd'")
            row = cur.fetchone()
            if row:
                return row[0]
            # 首次初始化：优先用环境变量注入的密码，否则随机生成
            initial = env("INIT_ADMIN_PASSWORD")
            if initial:
                log.info("用 INIT_ADMIN_PASSWORD 初始化管理员密码")
            else:
                initial = _generate_initial_password()
                _write_password_file(initial)
            hashed = generate_password_hash(initial)
            cur.execute(
                "INSERT INTO sys_config (config_key, config_value) VALUES ('admin_pwd', %s)",
                (hashed,),
            )
            # 标记「首次登录必须改密」
            cur.execute(
                "INSERT INTO sys_config (config_key, config_value) VALUES ('must_change', '1') "
                "ON DUPLICATE KEY UPDATE config_value='1'"
            )
'''

# ---- 登录后加 must_change 标记 ----
OLD_LOGIN = '''    if ok:
        failed_attempts.pop(client_ip, None)
        session["logged_in"] = True
        session.permanent = False
        log.info("登录成功：%s", client_ip)
        return jsonify({"status": "success"})'''

NEW_LOGIN = '''    if ok:
        failed_attempts.pop(client_ip, None)
        session["logged_in"] = True
        session.permanent = False
        # 首次登录（或用默认密码初始化）必须改密后才能用其它接口
        try:
            must = _cfg_raw("must_change") == "1"
        except Exception:  # noqa: BLE001
            must = False
        session["must_change"] = must
        log.info("登录成功：%s（首次登录需改密：%s）", client_ip, must)
        return jsonify({"status": "success", "must_change": must})'''

# ---- 强制改密拦截 ----
OLD_GUARD = '''@app.before_request
def csrf_guard():'''

NEW_GUARD = '''_MUST_CHANGE_ALLOWED = {
    "/login", "/logout", "/api/change_password", "/health", "/metrics",
    "/login.html", "/login_page", "/static",
}


@app.before_request
def must_change_guard():
    """首次登录必须改密：只放行「改密 / 登出 / 健康检查 / 指标」，其余 403。

    为什么要拦在服务端而不是前端跳转：
        前端可以被绕过（直接 curl 接口），改密强制必须由服务端保证。
    """
    if not session.get("must_change"):
        return None
    path = request.path
    if path in _MUST_CHANGE_ALLOWED or path.startswith("/api/change_password"):
        return None
    if path == "/" or path == "/index.html":
        return None          # 页面本身放行，前端据此弹出改密框
    return jsonify({"status": "error",
                    "msg": "首次登录必须修改密码后才能使用", "must_change": True}), 403


@app.before_request
def csrf_guard():'''

# ---- 改密成功后清标记 ----
OLD_CHANGE = '''    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE sys_config SET config_value = %s WHERE config_key = 'admin_pwd'",
                (generate_password_hash(new_pwd),),
            )
        conn.commit()'''

NEW_CHANGE = '''    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE sys_config SET config_value = %s WHERE config_key = 'admin_pwd'",
                (generate_password_hash(new_pwd),),
            )
            cur.execute(
                "INSERT INTO sys_config (config_key, config_value) VALUES ('must_change', '0') "
                "ON DUPLICATE KEY UPDATE config_value='0'"
            )
        conn.commit()'''


def main():
    t = APP.read_text(encoding="utf-8")

    if "_generate_initial_password" in t:
        print("  - 已改过，跳过")
        return 0

    for old, new, label in [
        (OLD_HASH, NEW_HASH, "初始密码：随机生成 + 落盘 + must_change 标记"),
        (OLD_LOGIN, NEW_LOGIN, "登录返回 must_change"),
        (OLD_GUARD, NEW_GUARD, "新增 must_change_guard"),
        (OLD_CHANGE, NEW_CHANGE, "改密成功后清除 must_change"),
    ]:
        if t.count(old) != 1:
            raise SystemExit("锚点异常（%s）：出现 %d 次" % (label, t.count(old)))
        t = t.replace(old, new, 1)
        print("  ✅ %s" % label)

    APP.write_text(t, encoding="utf-8")
    print("     app.py %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
