# -*- coding: utf-8 -*-
"""测试批量操作和素材更换。"""
import io
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, r'D:\deepseek文件区\manju\src')

BASE = "http://127.0.0.1:8501"
PROJ = "断剑月白"
TOK = None


def http(method, path, data=None, timeout=30):
    h = {"Content-Type": "application/json"}
    body = json.dumps(data, ensure_ascii=False).encode("utf-8") if data else None
    if TOK:
        h["Authorization"] = "Bearer " + TOK
    req = urllib.request.Request(BASE + path, data=body, method=method,
                                 headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:400]
    except Exception as e:
        return 0, repr(e)


def upload(path, filepath, kind="image"):
    """multipart 上传。"""
    with open(filepath, "rb") as f:
        content = f.read()
    boundary = "----TestBoundary"
    body = b""
    body += ("--%s\r\n" % boundary).encode()
    body += ('Content-Disposition: form-data; name="file"; filename="%s"\r\n'
             % os.path.basename(filepath)).encode()
    body += b"Content-Type: application/octet-stream\r\n\r\n"
    body += content + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode()

    url = BASE + path + "?kind=" + kind
    req = urllib.request.Request(url, data=body, method="POST")
    req.add_header("Content-Type", "multipart/form-data; boundary=" + boundary)
    if TOK:
        req.add_header("Authorization", "Bearer " + TOK)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()[:300]
    except Exception as e:
        return 0, repr(e)


def main():
    global TOK
    st, body = http("POST", "/api/auth/login",
                    {"username": "admin", "password": "_3faij-45Ks3L63-9h"})
    if st != 200:
        print("登录失败")
        return
    TOK = json.loads(body)["token"]
    proj = urllib.parse.quote(PROJ)

    print("=" * 68)
    print("测试 9：批量操作 + 素材更换")
    print("=" * 68)
    print()

    # ---------- 9a. 批量操作列表 ----------
    print("9a. 批量操作类型")
    st, body = http("GET", "/api/batch/ops")
    if st == 200:
        ops = json.loads(body).get("ops") or []
        for o in ops:
            print("  - %s: %s" % (o["name"], o["desc"][:40]))
    print()

    # ---------- 9b. 批量预览 ----------
    print("9b. 批量预览（redo 3 个镜头）")
    st, body = http("POST", "/api/batch/%s/1/preview" % proj,
                    {"op": "redo", "shots": [1, 2, 3]})
    if st == 200:
        d = json.loads(body)
        print("  op: %s  影响: %d 镜" % (d.get("op"), d.get("count")))
        print("  大小: %.1f MB" % d.get("total_size_mb", 0))
    else:
        print("  ❌ %s %s" % (st, body[:150]))
    print()

    # ---------- 9c. 批量删除（需确认）----------
    print("9c. 批量删除（不带 token 应 403）")
    st, body = http("POST", "/api/batch/%s/1/execute" % proj,
                    {"op": "delete", "shots": [1]})
    print("  状态: %s %s" % (st, "✅ 正确拒绝" if st == 403 else "❌"))
    print()

    # ---------- 9d. 批量删除（带确认）----------
    print("9d. 批量删除（申请确认 → 执行）")
    st, body = http("POST", "/api/confirm/request",
                    {"op": "batch.delete",
                     "params": {"project": PROJ, "chapter": 1, "shots": [1]}},
                    )
    if st == 200:
        cd = json.loads(body)
        ctoken = cd["token"]
        print("  申请 token: %s..." % ctoken[:10])
        print("  预览: %s" % (cd.get("preview", {}).get("summary", "")[:60]))

        st2, body2 = http("POST", "/api/batch/%s/1/execute" % proj,
                          {"op": "delete", "shots": [1],
                           "confirm_token": ctoken})
        if st2 == 200:
            d = json.loads(body2)
            print("  执行: 成功 %d 释放 %.1f MB trash_id=%s"
                  % (len(d.get("success") or []),
                     d.get("freed_mb", 0), d.get("trash_id", "")[:20]))
        else:
            print("  ❌ 执行失败: %s %s" % (st2, body2[:150]))
    else:
        print("  ❌ 申请失败: %s %s" % (st, body[:150]))
    print()

    # ---------- 9e. 回收站（确认删除进了回收站）----------
    print("9e. 回收站检查")
    st, body = http("GET", "/api/trash")
    if st == 200:
        d = json.loads(body)
        stt = d.get("stats") or {}
        print("  条目: %d  占用: %.1f MB" % (stt.get("count", 0),
                                            stt.get("total_mb", 0)))
        for it in (d.get("items") or [])[:2]:
            print("    %s  op=%s  %d 个文件" %
                  (it.get("id", "")[:22], it.get("op", ""),
                   len(it.get("items") or [])))
    print()

    # ---------- 9f. 素材上传更换 ----------
    print("9f. 素材上传更换")
    # 造一个测试图片
    from PIL import Image
    tmp = os.path.join(os.environ["TEMP"], "test_upload.png")
    Image.new("RGB", (64, 64), (200, 50, 50)).save(tmp)

    st, body = upload("/api/assets/%s/1/shot_001/upload" % proj, tmp, "image")
    if st == 200:
        d = json.loads(body)
        r = d.get("result") or {}
        print("  ✅ 上传成功")
        print("    目标: %s" % r.get("target", ""))
        print("    备份: %s" % r.get("backup", "(无)"))
        print("    大小: %d bytes" % r.get("size", 0))
    else:
        print("  ❌ %s %s" % (st, body[:200]))
    print()

    # ---------- 9g. 素材详情（看变体）----------
    print("9g. 素材详情（应该有变体了）")
    st, body = http("GET", "/api/assets/%s/1/shot_001" % proj)
    if st == 200:
        d = json.loads(body)
        print("  变体数: %d" % len(d.get("variants") or []))
        for v in (d.get("variants") or [])[:3]:
            print("    %s seed=%s %d KB" %
                  (v.get("version"), v.get("seed"),
                   (v.get("size") or 0) // 1024))
    print()

    # ---------- 9h. 还原变体 ----------
    variants = []
    if st == 200:
        variants = json.loads(body).get("variants") or []
    if variants:
        ver = variants[0].get("version")
        print("9h. 还原变体 %s（申请确认 → 执行）" % ver)
        st, body = http("POST", "/api/confirm/request",
                        {"op": "asset.restore",
                         "params": {"project": PROJ, "chapter": 1,
                                    "shot": "shot_001", "version": ver,
                                    "kind": "image"}})
        if st == 200:
            cd = json.loads(body)
            st2, body2 = http(
                "POST", "/api/assets/%s/1/shot_001/restore" % proj,
                {"version": ver, "kind": "image",
                 "confirm_token": cd["token"]})
            if st2 == 200:
                d2 = json.loads(body2)
                print("  ✅ %s" % d2.get("msg", "")[:60])
            else:
                print("  ❌ %s %s" % (st2, body2[:150]))
        else:
            print("  ❌ 申请失败: %s" % body[:100])
    else:
        print("9h. 跳过（没有变体）")

    # 清理测试文件
    try:
        os.unlink(tmp)
    except OSError:
        pass

    print()
    print("=" * 68)
    print("测试完成")
    print("=" * 68)


if __name__ == "__main__":
    main()
