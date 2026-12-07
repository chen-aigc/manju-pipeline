# -*- coding: utf-8 -*-
"""D1 的前端配套：首次登录必须改密（服务端已拦，前端要给出出路）。

为什么要动前端：
    服务端强制 403 之后，如果前端不提示，用户会看到「设备列表一直空/报错」，
    却不知道要去改密码 —— 等于把人锁在门外还不告诉他钥匙在哪。

改动：
    login.html  登录返回 must_change=true 时，记标记并跳转
    index.html  检测到标记（或 /api/devices 返回 403 must_change）→ 强制弹改密框
                改密框不可关闭（点遮罩/ESC 都不行），改完照原流程重新登录
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

R = Path(r"D:\deepseek文件区\github-it-monitor")
LOGIN = R / "templates/login.html"
INDEX = R / "templates/index.html"


def patch_login():
    t = LOGIN.read_text(encoding="utf-8")
    if "must_change" in t:
        print("  - login.html 已改过")
        return
    old = """            if (resData.status === 'success') {
                localStorage.setItem('isLogin', 'true');
                window.location.href = window.plus ? 'index.html' : '/';"""
    new = """            if (resData.status === 'success') {
                localStorage.setItem('isLogin', 'true');
                // 首次登录（初始密码还没改过）：带上标记，让首页强制弹改密框
                if (resData.must_change) {
                    localStorage.setItem('mustChange', '1');
                } else {
                    localStorage.removeItem('mustChange');
                }
                window.location.href = window.plus ? 'index.html' : '/';"""
    if t.count(old) != 1:
        raise SystemExit("login.html 锚点异常：%d" % t.count(old))
    LOGIN.write_text(t.replace(old, new, 1), encoding="utf-8")
    print("  ✅ login.html：登录后记录 mustChange 标记")


def patch_index():
    t = INDEX.read_text(encoding="utf-8")
    if "mustChange" in t:
        print("  - index.html 已改过")
        return

    # 1) fetchDevices 遇到 403 must_change → 强制改密
    old_fetch = """    function fetchDevices() {
        fetch(API_BASE + '/api/devices', { credentials: 'include' })
            .then(res => {
                if (res.status === 401) {"""
    new_fetch = """    // 首次登录必须改密：弹窗不可关闭，改完才能继续用
    function forcePasswordChange() {
        const modalEl = document.getElementById('pwdModal');
        if (!modalEl || !window.bootstrap) return;
        if (modalEl.dataset.forced === '1') return;
        modalEl.dataset.forced = '1';
        modalEl.setAttribute('data-bs-backdrop', 'static');
        modalEl.setAttribute('data-bs-keyboard', 'false');
        bootstrap.Modal.getOrCreateInstance(modalEl, { backdrop: 'static', keyboard: false }).show();
        showToast('首次登录，请先修改初始密码', true);
    }

    function fetchDevices() {
        fetch(API_BASE + '/api/devices', { credentials: 'include' })
            .then(res => {
                if (res.status === 403) {
                    // 服务端要求改密（session.must_change）
                    forcePasswordChange();
                    throw new Error("需要先修改密码");
                }
                if (res.status === 401) {"""
    if t.count(old_fetch) != 1:
        raise SystemExit("index.html fetchDevices 锚点异常")
    t = t.replace(old_fetch, new_fetch, 1)

    # 2) 页面初始化时检查标记
    old_init = """    fetchDevices();
    setInterval(fetchDevices, 10000);"""
    new_init = """    if (localStorage.getItem('mustChange') === '1') {
        forcePasswordChange();
    }
    fetchDevices();
    setInterval(fetchDevices, 10000);"""
    if t.count(old_init) != 1:
        raise SystemExit("index.html 初始化锚点异常")
    t = t.replace(old_init, new_init, 1)

    # 3) 改密成功后清标记
    old_ok = """                if (resData.status === 'success') {
                    bootstrap.Modal.getInstance(document.getElementById('pwdModal')).hide();
                    showToast("修改成功，重新登录");"""
    new_ok = """                if (resData.status === 'success') {
                    localStorage.removeItem('mustChange');
                    bootstrap.Modal.getInstance(document.getElementById('pwdModal')).hide();
                    showToast("修改成功，重新登录");"""
    if t.count(old_ok) == 1:
        t = t.replace(old_ok, new_ok, 1)
        print("  ✅ index.html：改密成功后清标记")
    else:
        print("  ⚠️ index.html：改密成功分支锚点未匹配（不影响主流程）")

    INDEX.write_text(t, encoding="utf-8")
    print("  ✅ index.html：403 must_change 或本地标记 → 强制弹改密框")


def main():
    patch_login()
    patch_index()
    return 0


if __name__ == "__main__":
    sys.exit(main())
