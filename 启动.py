# -*- coding: utf-8 -*-
"""启动漫剧工厂：检查依赖 → 启动 Web → 打开浏览器。

用法：
    python 启动.py              正常启动（默认允许局域网访问）
    python 启动.py --restart    强制重启
    python 启动.py --local      只监听本机（不对局域网开放）

为什么默认监听 0.0.0.0：
    这套东西在多台电脑上的正确用法是「一台当主机，其他开浏览器访问」。
    数据（剧本/素材/成本账本）只有一份，天然一致；
    如果每台都装一份，成本记录就散在各自机器上，永远合不起来。

    监听 0.0.0.0 之后同网段任何人都能连，所以：
      · 内网可信环境可以直接用
      · 不要把这个端口映射到公网
      · 多人使用时先到「设置」里打开登录（默认是关的）
"""
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser

sys.stdout.reconfigure(encoding='utf-8')

BASE_DIR = r'D:\deepseek文件区\manju'
PYTHON = os.path.join(BASE_DIR, '.venv', 'Scripts', 'python.exe')
PORT = 8501

# 监听地址：
#   0.0.0.0   同网段其他机器可以访问（默认，方便多机共用一份数据）
#   127.0.0.1 只有本机
LOCAL_ONLY = '--local' in sys.argv
HOST = '127.0.0.1' if LOCAL_ONLY else '0.0.0.0'

# 本机访问用这个（不管监听哪个地址，自己连自己都走 127.0.0.1）
URL = 'http://127.0.0.1:%d' % PORT


def lan_ips():
    """列出本机的局域网 IPv4 地址。

    排序规则：默认出口网卡排第一（那才是同事该连的地址）。
    虚拟网卡（WSL / Docker / Hyper-V / VMware）排在后面，界面上会标注——
    实测一台开发机上能列出 4 个地址：
        192.168.0.102   真网卡（要的）
        192.168.75.1    VMware
        192.168.160.1   Docker
        172.31.160.1    WSL / Hyper-V
    不区分的话，同事会照着虚拟网卡的地址连，怎么都连不上。
    """
    primary = None
    try:
        # 连一个外部地址（UDP 不真的发包）来判断默认出口网卡
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(('8.8.8.8', 80))
            ip = s.getsockname()[0]
            if ip and not ip.startswith('127.'):
                primary = ip
        finally:
            s.close()
    except Exception:  # noqa: BLE001
        pass

    others = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ip = info[4][0]
            if ':' in ip or ip.startswith('127.'):
                continue
            if ip == primary or ip in others:
                continue
            others.append(ip)
    except Exception:  # noqa: BLE001
        pass

    out = []
    if primary:
        out.append({'ip': primary, 'likely_virtual': False})
    for ip in others:
        out.append({'ip': ip, 'likely_virtual': _is_virtual(ip)})
    return out


def _is_virtual(ip):
    """粗略判断是不是虚拟网卡地址（用于界面上加个提示，不影响功能）。"""
    parts = ip.split('.')
    if len(parts) != 4:
        return True
    # 以 .1 结尾的常见于虚拟网卡的网关
    if parts[3] == '1':
        return True
    # 172.17-31 是 Docker / WSL 的常用网段
    if ip.startswith('172.'):
        try:
            if 17 <= int(parts[1]) <= 31:
                return True
        except ValueError:
            return True
    return False


def port_open(port):
    """端口是否已被监听。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex(('127.0.0.1', port)) == 0


def health_ok():
    """API 是否响应。"""
    try:
        with urllib.request.urlopen(URL + '/api/health', timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def kill_port(port):
    """杀掉占用端口的进程。"""
    try:
        out = subprocess.run(
            ['netstat', '-ano'], capture_output=True, text=True, timeout=10)
        pids = set()
        for line in (out.stdout or '').split('\n'):
            if ':%d' % port in line and 'LISTENING' in line.upper():
                parts = line.split()
                if parts and parts[-1].isdigit():
                    pids.add(parts[-1])
        for pid in pids:
            subprocess.run(['taskkill', '/F', '/PID', pid],
                           capture_output=True, timeout=10)
        if pids:
            print("  已停止旧进程:", ', '.join(pids))
        return True
    except Exception as exc:
        print("  停止旧进程失败:", exc)
        return False


def main():
    restart = '--restart' in sys.argv

    print("=" * 56)
    print("  漫剧工厂")
    print("=" * 56)
    print()

    # 1. 检查 Python
    if not os.path.exists(PYTHON):
        print("❌ 找不到 Python:", PYTHON)
        input("\n按回车退出...")
        return 1
    print("✅ Python OK")

    # 2. 端口状态
    running = port_open(PORT)
    if running and health_ok():
        if restart:
            print("  强制重启...")
            kill_port(PORT)
            time.sleep(2)
            running = False
        else:
            print("✅ 服务已在运行")
            print()
            print("   本机打开:", URL)
            if not LOCAL_ONLY:
                ips = lan_ips()
                real = [x for x in ips if not x['likely_virtual']]
                if real:
                    print("   局域网地址:")
                    for x in real:
                        print("     http://%s:%d" % (x['ip'], PORT))
            webbrowser.open(URL)
            print()
            print("（窗口将在 3 秒后关闭）")
            time.sleep(3)
            return 0

    if running and not health_ok():
        print("⚠️ 端口被占用但服务无响应，强制重启")
        kill_port(PORT)
        time.sleep(2)

    # 3. 启动服务
    print("  启动服务...")
    env = os.environ.copy()
    env['PYTHONPATH'] = os.path.join(BASE_DIR, 'src')
    env['PYTHONIOENCODING'] = 'utf-8'

    proc = subprocess.Popen(
        [PYTHON, '-m', 'uvicorn', 'manju.web.server:app',
         '--host', HOST, '--port', str(PORT),
         '--log-level', 'warning'],
        cwd=BASE_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.CREATE_NO_WINDOW
        if sys.platform == 'win32' else 0,
    )

    # 4. 等服务起来
    for i in range(40):
        time.sleep(0.5)
        if health_ok():
            print("✅ 服务已就绪（%.1f 秒）" % ((i + 1) * 0.5))
            print()
            print("   本机打开:", URL)

            if LOCAL_ONLY:
                print("   （--local 模式：只有本机能访问）")
            else:
                ips = lan_ips()
                real = [x for x in ips if not x['likely_virtual']]
                fake = [x for x in ips if x['likely_virtual']]
                if real:
                    print()
                    print("   局域网其他电脑用下面地址访问：")
                    for x in real:
                        print("     http://%s:%d" % (x['ip'], PORT))
                    if fake:
                        print("   （另有 %d 个虚拟网卡地址，同事连不上，不用管）"
                              % len(fake))
                    print()
                    print("   如果其他电脑连不上，检查 Windows 防火墙是否放行了 %d 端口。"
                          % PORT)
                    print("   放行命令（管理员 PowerShell 执行一次）：")
                    print('     netsh advfirewall firewall add rule '
                          'name="manju" dir=in action=allow protocol=TCP localport=%d'
                          % PORT)
                elif fake:
                    print("   只检测到虚拟网卡地址（WSL/Docker 之类），")
                    print("   说明这台机器可能没连局域网。")
                else:
                    print("   （没检测到局域网地址，可能没连网线/WiFi）")

            print()
            print("   （可以直接关掉这个窗口，服务会继续运行）")
            time.sleep(2)
            return 0
        if proc.poll() is not None:
            print("❌ 服务启动失败（进程已退出）")
            input("\n按回车退出...")
            return 1

    print("⚠️ 服务启动超时")
    print("   手动检查:", URL)
    input("\n按回车退出...")
    return 1


if __name__ == '__main__':
    sys.exit(main())
