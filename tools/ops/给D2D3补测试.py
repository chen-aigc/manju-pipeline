# -*- coding: utf-8 -*-
"""给 D2（Key 只存 .env）和 D3（Cookie Secure 开关）补单测。

D2 要证明：
    1. save_ai_api_key 写进 .env、保留其它行、同步 os.environ
    2. .env 里已有 AI_API_KEY 时是「替换」不是「追加」
    3. ai_settings 优先读 .env，历史库值只作兜底（迁移前兼容）
    4. migrate_ai_key_from_db 会把库里的明文 Key 搬走并删掉该行

D3 要证明：
    COOKIE_SECURE 开关能真正落到 Flask 的 SESSION_COOKIE_SECURE 上
    （默认 0 —— 现在还是 HTTP，开了会导致登录不上，所以不能默认开）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\github-it-monitor\tests\test_units.py")

BLOCK = '''

# --------------------------------------------------------------------------
# AI Key 只存 .env（D2）与 Cookie Secure（D3）
# --------------------------------------------------------------------------
class TestAiKeyStorage:
    def test_写入_env_并保留其它行(self, monkeypatch, tmp_path):
        import app as m
        env_path = tmp_path / ".env"
        env_path.write_text("DB_PASSWORD=unit\\nDB_NAME=hotel\\n", encoding="utf-8")
        monkeypatch.setattr(m, "_env_file_path", lambda: str(env_path))
        monkeypatch.delenv("AI_API_KEY", raising=False)

        m.save_ai_api_key("sk-test-abc123")

        content = env_path.read_text(encoding="utf-8")
        assert "DB_PASSWORD=unit" in content, "不能把 .env 里其它配置冲掉"
        assert "AI_API_KEY=sk-test-abc123" in content
        import os
        assert os.environ.get("AI_API_KEY") == "sk-test-abc123"

    def test_已有_Key_时是替换不是追加(self, monkeypatch, tmp_path):
        import app as m
        env_path = tmp_path / ".env"
        env_path.write_text("AI_API_KEY=old-key\\nDB_NAME=hotel\\n", encoding="utf-8")
        monkeypatch.setattr(m, "_env_file_path", lambda: str(env_path))

        m.save_ai_api_key("new-key")

        content = env_path.read_text(encoding="utf-8")
        assert "new-key" in content
        assert "old-key" not in content, "旧 Key 必须被替换掉，不能留两份"
        assert content.count("AI_API_KEY=") == 1

    def test_ai_settings_优先读_env(self, monkeypatch, tmp_path):
        import app as m
        monkeypatch.setenv("AI_API_KEY", "from-env")
        monkeypatch.setattr(m, "_cfg_get", lambda key, default="": (
            "from-db" if key == "ai_api_key" else default))
        assert m.ai_settings()["api_key"] == "from-env"

    def test_ai_settings_env_缺失时兜底读库(self, monkeypatch):
        """迁移前的老部署：Key 还在库里，不能因为升级就读不到。"""
        import app as m
        monkeypatch.delenv("AI_API_KEY", raising=False)
        monkeypatch.setattr(m, "_cfg_get", lambda key, default="": (
            "legacy-db-key" if key == "ai_api_key" else default))
        assert m.ai_settings()["api_key"] == "legacy-db-key"

    def test_迁移会把库里的明文搬走并删行(self, monkeypatch, tmp_path):
        import app as m
        env_path = tmp_path / ".env"
        env_path.write_text("DB_NAME=hotel\\n", encoding="utf-8")
        monkeypatch.setattr(m, "_env_file_path", lambda: str(env_path))
        monkeypatch.setattr(m, "_cfg_raw", lambda key: "legacy-key-xyz" if key == "ai_api_key" else None)

        deleted = []

        class _Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                deleted.append(sql)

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

        assert m.migrate_ai_key_from_db() is True
        assert "AI_API_KEY=legacy-key-xyz" in env_path.read_text(encoding="utf-8")
        assert any("DELETE FROM sys_config" in s for s in deleted), "迁移后必须删掉库里的明文"

    def test_没有历史_Key_时迁移什么都不做(self, monkeypatch):
        import app as m
        monkeypatch.setattr(m, "_cfg_raw", lambda key: None)
        assert m.migrate_ai_key_from_db() is False


class TestCookieSecure:
    def test_默认关闭_因为现在还是_HTTP(self):
        """开了 Secure 但站点是 HTTP → 浏览器不存 Cookie → 直接登录不上。"""
        import app as m
        assert m.app.config["SESSION_COOKIE_SECURE"] == m.COOKIE_SECURE
        if m.env("COOKIE_SECURE", "0") != "1":
            assert m.app.config["SESSION_COOKIE_SECURE"] is False

    def test_SameSite_仍然是_Lax(self):
        import app as m
        assert m.app.config["SESSION_COOKIE_SAMESITE"] == "Lax"
'''

if __name__ == "__main__":
    t = TEST.read_text(encoding="utf-8")
    if "TestAiKeyStorage" in t:
        print("  已存在，跳过")
        sys.exit(0)
    TEST.write_text(t.rstrip("\n") + "\n" + BLOCK, encoding="utf-8")
    print("  ✅ 追加 D2/D3 用例")
