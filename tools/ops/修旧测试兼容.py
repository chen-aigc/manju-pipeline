# -*- coding: utf-8 -*-
"""修旧测试的假对象，让它们兼容新逻辑（加锁 / 告警带 prefix）。

三处不兼容：
    1. 巡检现在先抢 GET_LOCK；假 cursor 的 fetchone 返回设备行 → 拿锁失败 → 跳过巡检
       → 让假 cursor 认出 GET_LOCK 查询并返回 1
    2. send_webhook_alert 现在带 prefix 关键字参数，旧 lambda 只接受一个参数
    3. 空设备用例同理（拿不到锁 → 提前返回 → 时间戳没更新）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

TEST = Path(r"D:\deepseek文件区\github-it-monitor\tests\test_units.py")


def patch(text, old, new, label):
    if old not in text:
        print("  ⚠️ 未匹配：%s" % label)
        return text
    print("  ✅ %s" % label)
    return text.replace(old, new, 1)


def main():
    t = TEST.read_text(encoding="utf-8")

    # 1) 假 cursor 支持 GET_LOCK / RELEASE_LOCK
    t = patch(t,
              '''    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0] if self.rows else None''',
              '''    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchall(self):
        return self.rows

    def fetchone(self):
        # 让假连接也能回答「巡检抢锁」：GET_LOCK 返回 1 表示拿到锁
        sql = self.executed[-1][0] if self.executed else ""
        if "GET_LOCK" in sql or "RELEASE_LOCK" in sql:
            return (1,)
        return self.rows[0] if self.rows else None''',
              "假 cursor 支持 GET_LOCK/RELEASE_LOCK")

    # 2) 旧 lambda 加上 prefix 参数
    t = t.replace('lambda m: sent.append(m) or True', 'lambda m, prefix="": sent.append(m) or True')
    t = t.replace('lambda msg, prefix="": sent.append(msg) or True', 'lambda msg, prefix="": sent.append(msg) or True')
    t = t.replace('lambda msg, prefix="": None', 'lambda msg, prefix="": None')
    t = t.replace('lambda msg, prefix="": True', 'lambda msg, prefix="": True')
    # 旧写法：lambda m: None（无 prefix）
    t = t.replace('monkeypatch.setattr(m, "send_webhook_alert", lambda m: None)',
                  'monkeypatch.setattr(m, "send_webhook_alert", lambda m, prefix="": None)')

    TEST.write_text(t, encoding="utf-8")

    # 3) 检查还有没有单参数 lambda
    left = [l for l in t.split("\n") if "send_webhook_alert" in l and "lambda" in l and "prefix" not in l]
    print("  仍缺 prefix 的 lambda: %d %s" % (len(left), [x.strip()[:60] for x in left]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
