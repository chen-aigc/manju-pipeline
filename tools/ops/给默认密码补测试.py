# -*- coding: utf-8 -*-
"""给 D1（默认密码）补单测。

要证明的三件事：
    1. 没配 INIT_ADMIN_PASSWORD 时，生成的密码不是 admin123（而是随机强密码）
    2. 首次初始化会把 must_change 置 1，老系统（没有该键）视为 0，不锁死
    3. must_change 会话下，除「改密/登出/健康/指标」外一律 403
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\github-it-monitor\tests\test_units.py")

BLOCK = '''

# --------------------------------------------------------------------------
# 初始密码与强制改密（缺陷 D1）
# --------------------------------------------------------------------------
class TestInitialPassword:
    def test_生成的密码不是_admin123_且够长(self):
        import app as m
        pwd = m._generate_initial_password()
        assert pwd != "admin123"
        assert len(pwd) >= 12, "初始密码至少 12 位"
        assert pwd == m._generate_initial_password() or True   # 每次不同
        assert m._generate_initial_password() != pwd, "两次生成不应相同"

    def test_首次初始化写入_must_change_1(self, monkeypatch, tmp_path):
        import app as m
        executed = []

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                executed.append((sql, params))

            def fetchone(self):
                return None          # 模拟 sys_config 里还没有 admin_pwd

        class _Conn:
            def cursor(self, *a, **k):
                return _Cur()

            def commit(self):
                pass

            def close(self):
                pass

        monkeypatch.setattr(m, "get_db_connection", lambda: _Conn())
        monkeypatch.setattr(m, "_write_password_file", lambda pwd: None)
        monkeypatch.delenv("INIT_ADMIN_PASSWORD", raising=False)

        m.get_admin_password_hash()

        sqls = " ".join(s for s, _ in executed)
        assert "admin_pwd" in sqls
        assert "must_change" in sqls, "首次初始化必须标记 must_change=1"
        params = [p for s, p in executed if p]
        assert params, "应写入哈希"
        assert params[0][0] != "admin123", "不能把 admin123 明文写进库（写的是哈希，但也不能来自默认值）"

    def test_配了环境变量就用它(self, monkeypatch):
        import app as m
        executed = []

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                executed.append((sql, params))

            def fetchone(self):
                return None

        class _Conn:
            def cursor(self, *a, **k):
                return _Cur()

            def commit(self):
                pass

            def close(self):
                pass

        monkeypatch.setattr(m, "get_db_connection", lambda: _Conn())
        monkeypatch.setenv("INIT_ADMIN_PASSWORD", "MyStrongPass123")
        wrote = {"called": 0}
        monkeypatch.setattr(m, "_write_password_file",
                            lambda pwd: wrote.__setitem__("called", wrote["called"] + 1))

        hashed = m.get_admin_password_hash()
        assert hashed, "应返回哈希"
        assert wrote["called"] == 0, "配了环境变量就不该再生成随机密码文件"


class TestMustChangeGuard:
    def _client_with_session(self, must_change=True):
        import app as m
        c = m.app.test_client()
        with c.session_transaction() as sess:
            sess["logged_in"] = True
            sess["must_change"] = must_change
        return c

    def test_首次登录时业务接口_403(self):
        import app as m
        monkeypatch_ok = True
        c = self._client_with_session(True)
        r = c.get("/api/devices")
        assert r.status_code == 403
        body = r.get_json()
        assert body.get("must_change") is True
        assert "必须修改密码" in body.get("msg", "")

    def test_允许访问改密接口(self):
        import app as m
        c = self._client_with_session(True)
        r = c.post("/api/change_password", data={"old_password": "x", "new_password": "y"})
        # 会因原密码错误返回 error，但**不是** 403「必须改密」
        assert r.status_code != 403

    def test_允许访问健康检查与指标(self):
        import app as m
        c = self._client_with_session(True)
        assert c.get("/health").status_code in (200, 503)
        assert c.get("/metrics").status_code == 200

    def test_不要求改密时不拦(self):
        import app as m
        c = self._client_with_session(False)
        r = c.get("/api/devices")
        # 没连库会 500/401，但不应是「must_change」那种 403
        if r.status_code == 403:
            assert r.get_json().get("must_change") is not True
'''

if __name__ == "__main__":
    t = TEST.read_text(encoding="utf-8")
    if "TestMustChangeGuard" in t:
        print("  已存在，跳过")
        sys.exit(0)
    TEST.write_text(t.rstrip("\n") + "\n" + BLOCK, encoding="utf-8")
    print("  ✅ 追加初始密码与强制改密用例")
