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

## 四、实测（2026-12-13，同算法 XXH64 对照）

| 场景 | Python + xxhash（单线程） | C++ + XXH64（线程池） | 加速 | 哈希一致 |
|---|---|---|---|---|
| 合成 250 文件 / 250 MB（页缓存热） | 1.34 秒 / 187 MB/s | 0.10 秒 / 2432 MB/s | 13x | 250/250 |
| 真实 projects 2036 文件 / 2155 MB（缓存已热） | 2.07 秒 / 1043 MB/s | 0.60 秒 / 3575 MB/s | 3.4x | 2036/2036 |

**旧版 18x 是拿 C++ XXH64 对比 Python blake2b 得来的 —— 算法成本本来就差一档，
不能算「语言加速」。同算法对照后是 13x（热）/ 3.4x（真实目录）。**

另一个真实教训：`std::filesystem` 在含非 UTF-8 文件名的目录上会抛
`Cannot convert character sequence` 并崩进程（真实 projects 目录触发过）。
已改成 Win32 宽字符 API（FindFirstFileW / CreateFileW）+ UTF-8 输出；
现在中文/emoji 文件名都能正常扫。

复现：`python tools\ops\原生指纹对比.py --real D:\...\projects`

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

---

# vectordb：本地向量检索（IVF-Flat）

> 给「角色记忆 / 场景锚点 / 台词检索」用的最小向量库：k-means 聚类 + 倒排表，能落盘、能批量查。
> 代码在 `native/vectordb/vdb.cpp`（约 380 行），Python 封装在 `src/manju/core/vectordb.py`。

## 为什么自己写

```
数据量    几万~几十万条，单机
需求      只要 top-k（余弦相似度），不要分布式、不要多租户
取舍      引 Milvus/Qdrant 得单独跑服务、多一套运维；这里一个 exe + 一个 .vdb 文件
```

## 命令

```powershell
vdb build  --vectors in.f32 --index out.vdb [--k 256] [--iters 8]
vdb search --index out.vdb --query q.f32 [--topk 10] [--nprobe 16]
vdb stats  --index out.vdb
```

```
输入 .f32   magic "FVEC" + dim(u32) + n(u64) + float32 数据（行主序）
索引 .vdb   magic "MJDV" + version + dim + n + k + 质心 + offsets + ids + 向量
输出       每行 {"q":查询序号,"id":N,"score":0.123}；计时走 stderr
```

## Python 用法

```python
from manju.core.vectordb import VectorIndex

idx = VectorIndex.build(vectors, k=256)     # vectors: (n, dim) float32
idx.save("roles.vdb")

idx = VectorIndex.load("roles.vdb")
idx.search(query, topk=5, nprobe=16)        # [(id, score), ...]
idx.search_many(queries, topk=5, nprobe=16) # 批量：一次进程调用
```

**没有 vdb.exe 时自动退回 numpy 暴力**（精确、慢一点），接口不变。

## 实测（2026-12-13）

| 方式（10 万 × 64，50 条查询） | ms/条 | recall@10 |
|---|---|---|
| numpy 同进程（精确） | **1.51** | 1.00 |
| Go 常驻（批量 HTTP） | 2.23 | 0.94 |
| C++ 每次起进程 | 50.9 | 0.95 |

复现：`python tools\ops\向量检索对比.py`

**诚实结论（旧版「Go 快 8x」是拿「每次起进程」当基线，已作废）**：

```
10 万 × 64 维：numpy 暴力只要 1.6ms/条 —— 这个规模直接用 numpy，IVF 加载成本摊不平
30 万 × 128 维 + 批量查询：IVF 才划算（总耗时 1.6x，纯扫描 1.9x）
向量库真正的价值：索引可落盘、可增量维护、不占 Python 内存（numpy 要让整矩阵常驻）
```

## 增量维护（add / delete，2026-12-13 加）

```powershell
vdb add --index roles.vdb --vectors more.f32 [--ids 100,101] [--out roles2.vdb]
vdb del --index roles.vdb --ids 3,7 [--out roles2.vdb]
```

```
· 复用已有质心（不重训 k-means），新向量按最近质心进倒排表
· 落盘仍整文件重写（O(n) IO），但省掉 k-means 与 embedding 重算
· 删除 = 按 id 过滤后重写；空桶查询时自然跳过
· 写回同路径时用 临时文件 + rename，写坏可恢复
```

Python：

```python
idx.add(vectors)          # 默认 id 从现有最大 id+1 往后编
idx.delete([3, 7])
```

**诚实边界**：这是「不重训的增量」，不是 O(1) 插入；50 万条以上要真正的分段/可写
倒排表，那时该换专业库。

## 召回兜底（精确回退）

```
索引 n ≤ MANJU_VDB_EXACT_MAX（默认 50000）时，search 自动全探测（=精确）
—— 小数据量下「赌 nprobe 的召回」没有意义，直接算准
```

## 设计取舍

```
· IVF 而不是 HNSW：HNSW 更快但实现复杂、删除困难；IVF 的「nprobe 换召回」好解释好调
· k-means 只在小样本（≤1 万）上跑：聚类只决定候选桶，精度靠 nprobe 兜
· 批量查询：进程启动 + 加载索引是固定成本，单条查询会被它淹没（40ms → 0.7ms）
· 归一化在写入和查询前各做一次：余弦 = 点积，省掉每次开方
```

---

# 接入业务路径：语义记忆检索（2026-12-13 加）

**不是 demo，是管线里真的在用**：`core/vector_mem.py` 的检索接了三档后端。

```
MANJU_VECTOR_BACKEND=numpy   默认，全量余弦（行为与以前完全一致）
MANJU_VECTOR_BACKEND=native  用 vdb.exe 建索引 + 本地 IVF 检索
MANJU_VECTOR_BACKEND=go      Go 服务常驻内存检索（需要 go-service 在跑）
```

实现要点：

```
· 索引按「记忆条数」缓存：条数不变零成本，新增记忆后自动重建
· 索引 id = SQLite 里的记忆 id（build 支持 --ids 外部 id 表）
· 任何异常（没编译 / Go 没起 / 维度不符）都静默退回 numpy，
  检索是业务路径，不能因为加速层拖死
```

测试：`tests/test_vector_mem_accel.py`（4 个用例：默认 numpy / native 结果结构一致 /
去重 / 原生缺失时回退）。

### 素材包导出时做重复检测（pack_export）

`python
res = export_pack("项目", 1)
res["duplicates"]        # {engine, files, bytes, dup_groups, wasted_bytes, groups}
# 同时落盘：素材包_xxx/05_时间轴/重复报告.json
# 有重复时 warnings 里会多一条：「素材包内有 N 组重复文件（可省 X MB）」
`

**为什么放在导出**：交付前是最有价值的时机 —— 剪辑拿到包就能看到
「镜 03 和镜 07 是同一张图」，避免重复劳动；原生工具缺失时退回 Python，结论一致。

测试：	ests/test_pack_duplicates.py（3 个用例：有重复 / 无重复 / 原生缺失回退）。

## 怎么在管线里启用

```powershell
# 1) 先编译原生工具（建索引需要 vdb.exe）
cd native; .\build.bat

# 2) 方案 A：只加速检索（不需要 Go 服务）
set MANJU_VECTOR_BACKEND=native

# 3) 方案 B：检索走 Go（先起服务，再设后端）
go-service\manju-service.exe -addr 127.0.0.1:8600 -workers 2 -token <token> --vdb <索引>
set MANJU_VECTOR_BACKEND=go
set MANJU_GO_TOKEN=<token>
```

## 任务调度也可以切到 Go（可选）

```powershell
set MANJU_JOB_BACKEND=go
set MANJU_GO_SERVICE=http://127.0.0.1:8600
```

默认仍是 `local`：本机单跑不需要额外进程；需要「重启不丢任务 / 并发上限统一」时再切。

---

# 调用链：C++ 是怎么被用上的

> 这一节回答一个容易被问倒的问题：**C++ 不是被链接进 Python/Go，而是以独立进程被调用。**
> 每条调用链、参数、回传格式、失败回退都写在下面。

## 一、总览（三种调用方式）

```
① Python → subprocess → fingerprint.exe    （素材指纹 / 重复检测）
② Python → subprocess → vdb.exe            （建索引 / 检索兜底 / 增量 add·del）
③ 手工命令行 → 直接跑 exe                   （调试 / CI selftest）

Go 服务不调用 C++：它直接用 Go 读 .vdb 文件（格式解析在 go-service/vdb.go）。
```

**为什么 Go 不调 C++**：检索是高频路径，每次起进程要重新读索引（实测 30~50ms/条）；
Go 常驻内存后单条降到亚毫秒。C++ 只负责「算一次」的重活（建索引 / 批量指纹）。

## 二、链路 ①：素材指纹

```
Python 调用方
  packages:
  ├─ core/native.py  fingerprint() / report()          ← 统一入口
  ├─ core/pack_export.py  _scan_duplicates()           ← 素材包导出时
  └─ tools/ops/素材清单.py / 原生指纹对比.py             ← 命令行工具
        │
        │  subprocess.run([exe, "--root", 目录, "--jobs", N])
        ▼
  native/bin/fingerprint.exe
        │  stdout: 每行一个 {"path","size","hash"}（UTF-8 JSONL）
        │  stderr: "files: N, jobs: M" + 警告
        ▼
  Python 解析 JSONL → duplicates() 分组 → 报告
```

**参数与回传**

```
--root <目录>    必填，递归扫描（跳过重解析点，深度上限 64）
--jobs N         线程池大小，默认 hardware_concurrency
--out <文件>      可选，输出写文件而不是 stdout
--selftest       不扫描，只校验 XXH64 标准向量（CI 用）
```

**失败回退**：`native.find_binary()` 找不到 exe → `core/native.py` 用
Python hashlib 兜底，接口不变；exe 崩溃/超时返回 None，调用方同样回退。

## 三、链路 ②：向量库（建索引与检索）

```
Python（入库，低频重活）
  core/vectordb.py
    VectorIndex.build(vectors, ids)
      │  写临时 .f32（magic "FVEC" + dim + n + float32）
      │  ids 非 0..n-1 时写 ids.txt
      │  subprocess.run([vdb.exe, "build", "--vectors", f, "--index", v, "--k", K, "--ids", ids])
      ▼
    vdb.exe  →  写 .vdb（magic "MJDV" + 版本 + dim + n + k + 质心 + offsets + ids + 向量）
      │
      ├─ VectorIndex.search()   → subprocess [vdb.exe, "search", "--index", ..., "--query", q.f32,
      │                            "--topk", K, "--nprobe", P]
      │                            stdout: 每行 {"q":序号,"id":N,"score":s}
      │                            stderr: {"load_ms":..,"scan_ms":..,"queries":N}
      ├─ VectorIndex.add()/delete() → subprocess [vdb.exe, "add|del", "--index", ..., "--ids", ...]
      └─ VectorIndex.stats()        → subprocess [vdb.exe, "stats", "--index", ...]
```

```
Go（检索，高频轻活）
  manju-service.exe --vdb <索引>
    go-service/vdb.go  read .vdb → 内存（centroids/offsets/ids/vectors）
    POST /vdb/search {query(s), topk, nprobe} → 纯内存扫描 → top-k
  Python 侧 VectorIndex.search_via_go() 只发 HTTP，不再起进程
```

**为什么检索有两条路**：单机批量场景（几十条查询）直接 `vdb.exe` 够了；
需要常驻/并发/多调用方时切 `MANJU_VECTOR_BACKEND=go`。

## 四、链路 ③：手工与 CI

```powershell
# 自检（CI 里跑）：XXH64 对照 python-xxhash 的 7 条标准向量
native\bin\fingerprint.exe --selftest

# 直接扫目录（调试）
native\bin\fingerprint.exe --root D:\素材 --jobs 8 --out D:\tmp\fp.jsonl

# 建索引 / 查规模（不经过 Python）
native\bin\vdb.exe build  --vectors v.f32 --index a.vdb --k 256
native\bin\vdb.exe stats  --index a.vdb
native\bin\vdb.exe search --index a.vdb --query q.f32 --nprobe 16 --topk 10
```

## 五、传参上的两个坑（都已处理）

```
① 中文路径
   cmd.exe 用系统 ANSI(GBK) 传参、g++/Windows API 期望 UTF-8/宽字符
   → native/build.bat 先把源码拷到 %TEMP% 再编译，产物拷回
   → fingerprint.cpp 的 arg_to_wide() 对 argv 先试 CP_UTF8 再试 CP_ACP

② 目录里存在非 UTF-8 文件名
   std::filesystem 的窄转换会抛 filesystem_error 直接崩进程（真实踩过）
   → 改用 Win32 FindFirstFileW / CreateFileW 全程宽字符，输出统一转 UTF-8
```

## 六、回传格式约定（跨语言契约）

```
fingerprint stdout   {"path":"...","size":N,"hash":"16位hex"} 每行一条
vdb search stdout    {"q":0,"id":7,"score":0.93} 每行一条（批量时 q 区分查询）
vdb add/del stdout   {"n":176,"k":16}
vdb stats stdout     {"n":176,"dim":8,"k":16,"nprobe":8}
所有 stderr          人类可读日志（计时、警告）；调用方只解析 stdout
```

**改格式时必须三处同改**：C++ 写 → Go 读（go-service/vdb.go）→ Python 解析
（core/vectordb.py），并跑 `tests/test_cross_lang.py` 一致性测试。
