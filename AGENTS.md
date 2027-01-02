# AGENTS.md

> 给 AI 编码助手看的极简约束。完整版见 [docs/开发规范.md](docs/开发规范.md)。

## 五条硬规矩

1. **注释写「为什么」，不写「做什么」**
   - `src/manju/**` 每个函数必须有 docstring
   - `tools/ops/**` 只要求模块顶部 docstring 说清动机与踩坑
   - 改完跑 `python tools/ops/注释密度检查.py`（注释率 ≥8%、docstring ≥60%）

2. **新路由加到 `src/manju/web/routers/<域>.py`，不要往 `server.py` 加**
   - `server.py` 只剩装配：app / 中间件 / include_router / serve
   - 共享设施放 `web/paths.py`（路径）/ `web/state.py`（单例）/
     `web/deps.py`（请求级）/ `web/helpers.py`（纯工具）

3. **相对导入层级**：`routers/*.py` 里访问 `manju.xxx` 用三个点
   `from ...core import ...`；访问 `manju.web.xxx` 用两个点 `from ..helpers import ...`。
   **绝不要** `from ..server import ...`（循环导入）。

4. **模块级常量要现读 config**，不要 import 时算好 —— 否则测试的
   `monkeypatch.setattr(config, ...)` 不生效（踩过，一次挂 15 个用例）。

5. **不碰真实数据**：
   - `.env` / 密码 / token 永不入库；**脚本里也不许硬编码**，用 `os.environ.get()`
     （2026-12-07 写死 PAT 导致 push 被 GitHub 拦过）
   - 测试必须只写临时目录（conftest 已兜底，新增外部写入口时同步关掉）
   - 改账本相关代码后跑一次 SQLite/MySQL 对账

## 改完必跑

```powershell
python tools\一键回归.py            # 服务在跑时 10 项
python -m pytest tests/ -q          # 1976 用例
python tools\ops\推送前检查.py       # 文档数字 + 生成物 + 测试 + ruff + 卫生
```

**新增 / 删除 / 重命名文件或脚本后，还要重新生成两份目录文档：**

```powershell
python tools\ops\生成文件说明.py      # → docs/文件说明.md
python tools\ops\生成脚本说明.py      # → docs/脚本使用说明.md
```

漏了不会导致功能错误，但会让「文件说明」缺文件、「脚本说明」缺脚本 ——
`tests/test_file_guide.py` / `test_script_guide.py` 会报，推送前检查也会拦。

改路由前后要对比 `openapi.json` 的路径数与操作数（必须一致）。
改了文档里的数字要同步代码，`tests/test_docs_consistency.py` 会校验。

## 编码

`.py/.md` = UTF-8 **无 BOM** + LF；`.bat` = UTF-8 无 BOM + CRLF + 首行 `chcp 65001`。
BOM 会让 `ast.parse` 报 `U+FEFF` 错误。
