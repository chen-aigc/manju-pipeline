# -*- coding: utf-8 -*-
"""第 3 步（补）：插入 /metrics 路由。

上一步没插进去的原因：判断条件写成 `if "/metrics" not in t`，
而配置注释里已经出现了 "/metrics" 字样 → 条件为假，整段被跳过。
（教训：判断「有没有插入过」要用**代码特征**，不要用出现过的字符串。）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

APP = Path(r"D:\deepseek文件区\github-it-monitor\app.py")

ROUTE = '''

@app.route("/metrics")
def metrics():
    """Prometheus 抓取点（默认只允许本机，见 METRICS_TOKEN）。

    为什么单独做一个文本接口而不塞进 /health：
        /health 是给 Nginx、systemd 判断「活着没」用的，返回 JSON；
        指标是给 Prometheus 周期性抓取的，格式要求是 text/plain 的 exposition format。
        两者受众不同，混一起会既不好读也不好抓。
    """
    if not _metrics_allowed():
        return jsonify({"status": "error", "msg": "指标接口不允许从该来源访问"}), 403
    return app.response_class(metrics_text(), mimetype="text/plain; version=0.0.4")
'''


def main():
    t = APP.read_text(encoding="utf-8")
    if '@app.route("/metrics")' in t:
        print("  - 路由已存在，跳过")
        return 0

    anchor = "    ), (200 if db_ok else 503)\n"
    if t.count(anchor) != 1:
        raise SystemExit("锚点数量异常：%d" % t.count(anchor))
    t = t.replace(anchor, anchor + ROUTE, 1)
    APP.write_text(t, encoding="utf-8")
    print("  ✅ /metrics 路由已插入；app.py %d 行" % len(t.split("\n")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
