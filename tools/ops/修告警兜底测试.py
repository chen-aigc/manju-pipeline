# -*- coding: utf-8 -*-
"""修测试里的假 webhook：之前不区分主/备渠道，备用渠道也被判失败。

问题：fake_post 用统一计数器，fail_times 次之内全失败，
      于是「主渠道失败后走备用」的用例里，备用渠道的请求也被算成失败。

修法：按 URL 区分 —— 主渠道按次数失败，备用渠道直接成功（除非显式要求全挂）。
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\github-it-monitor\tests\test_units.py")

OLD = '''    def _setup(self, m, monkeypatch, tmp_path, fail_times=99):
        """造一个「前 fail_times 次失败、之后成功」的假 webhook。"""
        monkeypatch.setattr(m, "ALERT_BACKLOG_FILE", str(tmp_path / "backlog.jsonl"))
        monkeypatch.setattr(m, "ALERT_RETRY_TIMES", 2)
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://primary/hook")
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "")
        state = {"n": 0, "urls": []}

        def fake_post(url, json=None, timeout=3):
            state["n"] += 1
            state["urls"].append(url)
            if state["n"] <= fail_times:
                raise m.requests.RequestException("conn refused")
            return _Resp(200)

        monkeypatch.setattr(m.requests, "post", fake_post)
        _reset_metrics()
        return state'''

NEW = '''    def _setup(self, m, monkeypatch, tmp_path, primary_fail_times=99,
               fallback_ok=True):
        """造一个假 webhook：主渠道前 N 次失败，备用渠道默认成功。

        按 URL 区分主/备是关键 —— 最早版本用统一计数器，
        导致「主渠道挂了走备用」的用例里备用渠道也被算成失败。
        """
        monkeypatch.setattr(m, "ALERT_BACKLOG_FILE", str(tmp_path / "backlog.jsonl"))
        monkeypatch.setattr(m, "ALERT_RETRY_TIMES", 2)
        monkeypatch.setattr(m, "WEBHOOK_URL", "http://primary/hook")
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "")
        state = {"primary_n": 0, "urls": []}

        def fake_post(url, json=None, timeout=3):
            state["urls"].append(url)
            if "primary" in url:
                state["primary_n"] += 1
                if state["primary_n"] <= primary_fail_times:
                    raise m.requests.RequestException("conn refused")
                return _Resp(200)
            if fallback_ok:
                return _Resp(200)
            raise m.requests.RequestException("fallback down")

        monkeypatch.setattr(m.requests, "post", fake_post)
        _reset_metrics()
        return state'''

REPLACEMENTS = [
    # 重试用例：主渠道第 1 次失败、第 2 次成功
    ('''        state = self._setup(m, monkeypatch, tmp_path, fail_times=1)  # 第 1 次失败，第 2 次成功
        assert m.send_webhook_alert("测试告警") is True
        assert state["n"] == 2, "应该重试一次后成功（实际调用 %d 次）" % state["n"]''',
     '''        state = self._setup(m, monkeypatch, tmp_path, primary_fail_times=1)
        assert m.send_webhook_alert("测试告警") is True
        assert state["primary_n"] == 2, "应该重试一次后成功（实际 %d 次）" % state["primary_n"]'''),
    # 备用渠道用例
    ('''        state = self._setup(m, monkeypatch, tmp_path, fail_times=99)
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "http://fallback/hook")''',
     '''        state = self._setup(m, monkeypatch, tmp_path, primary_fail_times=99)
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "http://fallback/hook")'''),
    # 两渠道全挂
    ('''        self._setup(m, monkeypatch, tmp_path, fail_times=99)
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "http://fallback/hook")
        assert m.send_webhook_alert("这条会丢到盘里") is False''',
     '''        self._setup(m, monkeypatch, tmp_path, primary_fail_times=99, fallback_ok=False)
        monkeypatch.setattr(m, "FALLBACK_WEBHOOK", "http://fallback/hook")
        assert m.send_webhook_alert("这条会丢到盘里") is False'''),
]


def main():
    t = TEST.read_text(encoding="utf-8")
    if "primary_fail_times" in t:
        print("  - 已修过")
        return 0
    if OLD not in t:
        raise SystemExit("_setup 锚点不匹配")
    t = t.replace(OLD, NEW, 1)
    for old, new in REPLACEMENTS:
        if old not in t:
            print("  ⚠️ 未匹配：%r..." % old[:40])
            continue
        t = t.replace(old, new, 1)
        print("  ✅ 用例已适配")
    TEST.write_text(t, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
