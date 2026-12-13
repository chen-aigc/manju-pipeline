# native：C++ 加速层（素材指纹）

> 管线里唯一值得用 C++ 的地方：**扫描几万个文件算内容指纹**。
> 不是「为了用 C++ 而用」——这里 Python 每个文件都要 open/read/update 三次解释器调用，
> 文件一多就明显；C++ 一个进程 + 线程池 + 自己实现的 XXH64 把这段压到 IO 上限。

---

## 一、它做什么

```
fingerprint.exe --root <目录> [--jobs N] [--out out.jsonl]

输出（JSON Lines，每行一个文件）：
{"path":"D:\\a\\b.png","size":123456,"hash":"13d0d0c8bac410af"}
```

同内容必然同 hash（稳定、跨次运行可比）。系统用于：

```
素材去重      同一张定妆照/同一段素材重复了几份
增量上传      这次比上次多了哪些文件（按 hash 比对）
重复出图检测  两次生成出了同一张图（说明 seed/提示词没生效）
```

## 二、怎么编

```powershell
# 需要 MSYS2 的 g++（本机已装：D:\_tools\msys64\ucrt64\bin）
cd native
.\build.bat
# 产物：native\bin\fingerprint.exe（静态链接，拷到别的机器也能跑）
```

**为什么 build.bat 要先拷到 %TEMP% 编译**：cmd.exe 用 GBK 传路径、g++ 期望 UTF-8，
直接从中文路径编译会报 `cannot open output file ...`；在 ASCII 临时目录编译完再拷回来。

## 三、Python 侧

```python
from manju.core import native

report = native.report("D:/素材目录")
# {"engine": "native", "files": 250, "bytes": 262144000,
#  "dup_groups": 51, "wasted_bytes": 52428800, "duplicates": {...}}
```

**自动降级**：`native/bin/fingerprint.exe` 不存在时退回纯 Python（`hashlib`），
接口不变，只是慢一点；测试因此不依赖是否编译过。

## 四、实测（2026-12-13，250 个文件 / 250 MB）

```
Python 兜底 : 1.63 秒   153 MB/s
C++ 原生    : 0.09 秒  2768 MB/s
加速比      : 18.1x
重复组      : Python 51 / C++ 51 → 完全一致
```

复现：`python tools\ops\原生指纹对比.py`

> 说明：这是页缓存热的情况下限差异；冷盘时差距会缩小到 IO 上限，但仍比 Python 快。

## 五、设计取舍

```
· 自己实现 XXH64（约 80 行）而不是引第三方库：少一个依赖，编译器内联更快
· 1MB 一块读：大文件少 syscall，小文件也不浪费
· 线程数默认 hardware_concurrency：IO 密集时多线程主要掩盖延迟
· 不解析图片内容（不依赖 stb_image）：先解决「同文件去重」，近似图去重以后再说
```

## 六、已知边界

```
· 只做「完全相同内容」去重，不做感知哈希（近似图）——需要解码库，下一步再说
· 路径按 UTF-8 输出，中文路径可用；但非 Windows 平台未验证
· 不做增量（每次都全量扫）；上万文件全量仍很快
```
