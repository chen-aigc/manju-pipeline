# go-service：管线服务层（Go）

> 这是「Go + Python 混血」的第一块：**Python 负责编排，Go 负责调度**。
> 原 `manju` 仓库一行没动；这里是复制出来的实验分支 `manju-hybrid`。

---

## 一、为什么拆

```
Python 擅长      调模型、写 prompt、插件、账本、评测
Python 不擅长    并发调度、子进程生命周期、超时/取消、单文件部署
Go 擅长           goroutine 池、context 取消、交叉编译单文件、内存可控
```

**边界原则：Go 不碰业务逻辑，只负责「按并发跑命令并报告结果」。**

```
Python 提交任务  →  Go 排队/并发/超时/取消  →  Python 收结果（stdout/状态/退出码）
```

---

## 二、接口（HTTP + JSON）

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/health` | `{ok, workers, queued, running}` |
| POST | `/jobs` | 提交 `{name, argv[], cwd, timeout_sec, idem_key}` → `{id, created}` |
| GET | `/jobs` | 列任务（`?status=failed` 过滤） |
| GET | `/jobs/{id}` | 查单个任务（状态/输出/退出码） |
| DELETE | `/jobs/{id}` | 取消排队/运行中的任务 |

**任务状态**：`queued → running → succeeded / failed / cancelled`

**内置的三个能力**（都是管线里真实需要过的）：

```
并发上限     -workers N，不会因为提交 100 集把机器打爆
超时         timeout_sec，到点由 Go 切断子进程（Python 里做这个很容易漏）
幂等         idem_key 相同且未失败 → 直接返回旧任务，不重复跑
```

---

## 三、跑起来

```powershell
# 1) 编译（Go 1.23+）
cd go-service
go build -o manju-service.exe .

# 2) 起服务
.\manju-service.exe -addr 127.0.0.1:8600 -workers 2

# 3) 验证
curl http://127.0.0.1:8600/health
```

Python 侧：

```python
from manju.core.goservice import GoService

svc = GoService()                     # 默认 127.0.0.1:8600，可用 MANJU_GO_SERVICE 覆盖
jid, created = svc.submit("一集", ["python", "-m", "manju.core.orchestrator", "--chapter", "1"],
                          cwd="D:/.../manju", timeout_sec=3600, idem_key="ch1-run1")
job = svc.wait(jid, poll=0.5)
print(job["status"], job["stdout"][-500:])
```

**一条命令验证整条链路**：

```powershell
python tools\ops\混血演示.py
```

实测输出（2026-12-13）：

```
健康检查: {'ok': True, 'workers': 2, 'queued': 0, 'running': 0}
演示 1：3 个任务并发，总耗时 2.7 秒（串行 ≥3.6 秒）
演示 2：幂等提交，第二次 created=False，id 相同=True
演示 3：sleep 10s + timeout 2s → failed / 超时（2s）
```

---

## 四、代码结构

```
go-service/
├── main.go        启动参数 + 路由注册
├── store.go       任务表（内存 + 互斥锁）、状态机、幂等 key、取消
├── worker.go      worker 池、context 超时、输出截断（保留尾部 64KB）
├── api.go         HTTP 处理（/health /jobs /jobs/{id}）
└── service_test.go  Go 单测：幂等 / 跑命令 / 超时 / 取消
src/manju/core/goservice.py   Python 客户端（标准库 urllib，不引第三方依赖）
tests/test_goservice.py       客户端单测 7 个（不依赖真服务）
tools/ops/混血演示.py          端到端演示脚本
```

---

## 五、已知边界（下一步）

```
· 状态已持久化（见第六节），但只保留最近的任务表，没有历史清理策略
· 没有鉴权：只监听 127.0.0.1，公网必须加 token
· 没有限流：worker 数固定，队列满会阻塞 Enqueue（1024 缓冲）
· 输出截断在 64KB：完整日志应由任务自己写文件
· C++ 留作「性能层」：本机已装 gcc 16.2 / cmake 4.5，等有真实热点再上
```

---

## 六、状态持久化（2026-12-13 加）

**问题**：Go 服务重启（升级 / 崩了 / 手动 kill）后任务表全丢，等于「这一集白等了」。

**做法**：每次状态变化整表原子写 `state.json`（临时文件 + fsync + rename）；
启动时读回来并做「重启后修正」：

| 重启前状态 | 重启后 | 理由 |
|---|---|---|
| `queued` | 重新入队 | 还没跑，重跑安全（幂等 key 兜底） |
| `running` | `failed`，错误信息「服务重启，执行中断」 | 子进程已随父进程消失，谎称成功更糟 |
| `succeeded` / `failed` / `cancelled` | 原样保留 | Python 侧随时可查结果 |

**实测**（`D:\tmp\e2e_state_test.py`，真实 kill 进程再启动）：

```
杀进程前: quick=succeeded long=running queued=queued   state.json 1570 字节
重启后:   quick=succeeded / long=failed「服务重启，执行中断」/ queued=succeeded(重新跑完)
```

**用法**：

```powershell
.\manju-service.exe -addr 127.0.0.1:8600 -workers 2 -state state.json
.\manju-service.exe -state ""          # 不持久化（跑测试/临时用）
```

---

## 六点五、向量检索：检索在 Go，入库在 Python（2026-12-13 加）

**为什么这么分**：入库是低频重活（算 embedding、建索引、落盘），检索是高频轻活（top-k）。
Python 负责入库，Go 常驻内存负责检索 —— 省掉「每次查询都启动进程 + 读整个索引」。

```
Python  ├─ 算 embedding / 归一化
        ├─ 调 vdb.exe 建 .vdb（IVF-Flat）
        └─ POST /vdb/reload  ──────────► Go 服务换索引（不用重启）
                                          │
检索请求  POST /vdb/search {query, topk, nprobe}
                                          ▼
                                    Go 内存里扫 nprobe 个倒排表 → top-k
```

**接口**：

| 方法 | 路径 | 说明 |
|---|---|---|
| GET | `/vdb/stats` | 索引规模 / 路径 / 内存占用 |
| POST | `/vdb/search` | `{query: [...], topk, nprobe}` → `{results: [{id, score}], n}` |
| POST | `/vdb/reload` | `{path?: "..."}`：首次加载或换索引 |

**启动**：

```powershell
# 启动即加载索引
.\manju-service.exe -addr 127.0.0.1:8600 -workers 2 --vdb D:\data\assets.vdb
```

**Python 侧**（`manju.core.vectordb`）：

```python
idx = VectorIndex.build(vectors, k=128)
idx.save("assets.vdb")
idx.reload_go()                                  # 通知 Go 换索引
idx.search_via_go([query], topk=10, nprobe=16)   # 检索走 Go
idx.go_stats()                                   # 确认 reload 生效
```

**实测**（10 万条 × 64 维，50 条查询，三方对照）：

```
方式                     ms/条    recall@10
numpy 同进程（精确）      1.51     1.00
Go 常驻（批量 HTTP）      2.23     0.94
C++ 每次起进程            50.9     0.95
```

**结论**：数据量小时同进程 numpy 往往更快；Go 的价值在并发、进程隔离、索引常驻不占
Python 内存 —— 旧版「8x」是拿「每次起进程」当基线，已作废。

---

## 六点八、观测性：/metrics + trace（2026-12-13 加）

**为什么不上 Prometheus**：单机服务、没有 Grafana，引客户端只是多一个依赖；
先把「请求量 / 失败量 / 平均延迟 / 队列深度 / 任务终态 / 检索次数」以 JSON 暴露，
字段命名对齐 Prometheus 习惯，将来接监控不用重排。

```powershell
curl http://127.0.0.1:8600/metrics     # 免鉴权，和 /health 一样
```

```json
{"uptime_sec":2,"requests_total":4,"requests_failed":0,"request_avg_ms":5.955,
 "jobs_submitted":1,"jobs_succeeded":1,"jobs_failed":0,"jobs_cancelled":0,
 "jobs_queued":0,"jobs_running":0,"workers":1,
 "vdb_searches":0,"vdb_reloads":0,"auth_failures":0,"vdb":null}
```

**trace**：每个请求分配 `X-Trace-Id`（Python 提交任务时传 `job.id`），
Go 每条请求打一行 JSON 日志：

```json
{"ts":"2026-12-13T18:20:25+08:00","trace":"trace-demo-2","method":"POST",
 "path":"/jobs","status":200,"ms":5.34}
```

一次「提交 → 执行 → 检索」在日志里靠 trace 串起来（grep 一个 id 就能看到全链路）。

---

## 六点九、管线里怎么启用

```powershell
# 检索走 Go
set MANJU_VECTOR_BACKEND=go
set MANJU_GO_TOKEN=<token>
# 任务调度走 Go（可选，默认 local）
set MANJU_JOB_BACKEND=go
```

细节见 `native/README.md` 的「接入业务路径」。

## 七、Python 侧接入（2026-12-13 加）

**目标**：让 `JobManager` 不再自己开线程跑任务，把并发/超时/取消/重启恢复交给 Go。

```
JobManager(backend="go")         # 或环境变量 MANJU_JOB_BACKEND=go
   │  submit() → 本地队列（保留优先级/排队位置语义）
   ▼
_execute() → _run_go()
   │  写 payload.json（项目/集数/阶段/providers/进度与结果文件路径）
   ▼
Go 服务 POST /jobs（idem_key = job.id，不会重复跑）
   │  worker 起子进程：python -m manju.core.jobcmd --payload payload.json
   ▼
jobcmd 跑完写 result.json（status/results/error）
   │  Python 轮询 /jobs/{id} 拿状态、读 progress.jsonl 更新进度
   ▼
job.status / job.progress / job.result 与本地执行完全一致
```

**新增文件**：

```
src/manju/core/jobcmd.py    单任务执行入口（payload → progress.jsonl → result.json）
src/manju/web/goexec.py     提交/轮询/取消/结果回收（与 jobs.py 解耦）
tests/test_go_backend.py    7 个单测（payload/进度/取消/失败兜底/dry-run）
tools/ops/Go并发演示.py      端到端演示（dry_run，不需要模型 key）
```

**实测**（Go `-workers 2`，Python `max_concurrent=4`，4 个任务 dry-run）：

```
后端: go | Python 侧并发位: 4
4 个任务全部 done，进度 3/3，总耗时 1.5 秒
```

**彻底异步（2026-12-13 下半场）**：Python 侧不再有「一个线程等一个任务」。

```
_submit_loop    取队列 → 提交 Go → 写映射 → 立刻取下一个（不等执行）
_monitor_loop   单线程轮询所有在跑任务：回传进度 / 转发取消 / 终态收尾
_finish_job     两条路径共用收尾：进度追踪器、告警、时间戳、runtime、落盘
```

**意义**：

```
并发上限只有一处     Go 的 -workers；Python 的 max_concurrent 不再决定执行并发
提交延迟             submit 4 个任务共 30 毫秒（以前每个都要等跑完）
异常隔离             单个任务崩了不影响监控线程和其他任务
```

**回退**：`backend="local"`（默认）或环境变量 `MANJU_JOB_BACKEND=local`，行为与原来一致。

---

## 八、和原仓库的关系

```
D:\deepseek文件区\manju        正在用的版本，一行没改
D:\deepseek文件区\manju-hybrid 复制出来做混血实验（本目录）
```

**先在这里验证，跑通且值得再合回主仓库；不合就直接丢，主仓库不受影响。**
