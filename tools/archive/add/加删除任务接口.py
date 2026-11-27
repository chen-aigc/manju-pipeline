# -*- coding: utf-8 -*-
"""补「删除任务记录」的接口。

为什么需要：
    目前删任务只能直接改 projects/_jobs.json。但服务在跑的时候，
    JobManager 把任务存在内存里，直接改文件会被它下一次保存覆盖回去。

    这个问题在安全测试上已经暴露过：cleanup 删了文件，
    但界面上那个 __sec_test__ 任务还在 —— 因为内存里还有，
    下次 _save() 又写回去了。

    所以需要一个正规的删除接口：manager 里删 + 落盘。

设计：
    DELETE /api/jobs/{job_id}
    · 正在跑的任务不允许删（先取消）
    · 删掉之后顺便清掉 projects/_trash 之外的残留（项目目录不动，
      因为同一个项目可能有别的集数）
"""
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

n = 0


def rep(path, old, new, label):
    global n
    p = Path(path)
    t = p.read_text(encoding="utf-8")
    if old not in t:
        print("  ❌ %s" % label)
        return
    p.write_text(t.replace(old, new, 1), encoding="utf-8")
    n += 1
    print("  ✅ %s" % label)


# ---------- 1. JobManager.delete ----------
JOBS = r"D:\deepseek文件区\manju\src\manju\web\jobs.py"
rep(JOBS,
    "    def list(self, limit=50):",
    '''    def delete(self, job_id):
        """删除一条任务记录（内存 + 磁盘）。

        正在跑的不能删 —— 先取消，等它停下来再删。
        返回 (ok, reason)。
        """
        with self._lock:
            j = self.jobs.get(job_id)
            if j is None:
                return False, "任务不存在"
            if j.status in ("queued", "running", "pending"):
                return False, "任务还在跑，先取消再删"
            del self.jobs[job_id]
            self._running_ids.discard(job_id)
        self._save()
        return True, ""

    def list(self, limit=50):''',
    "JobManager.delete")

# ---------- 2. DELETE 路由 ----------
SERVER = r"D:\deepseek文件区\manju\src\manju\web\server.py"
rep(SERVER,
    '''@app.post("/api/jobs/{job_id}/cancel")''',
    '''@app.delete("/api/jobs/{job_id}")
def delete_job(job_id: str):
    """删除一条任务记录。

    清理测试残留、删掉不想要的失败任务都走这里。
    不直接改 _jobs.json 的原因：服务在跑时内存里的副本会把它覆盖回去。
    """
    ok, reason = manager.delete(job_id)
    if not ok:
        raise HTTPException(409 if "跑" in reason else 404, reason)
    return {"ok": True, "deleted": job_id}


@app.post("/api/jobs/{job_id}/cancel")''',
    "DELETE /api/jobs/{job_id} 路由")

print()
print("共改 %d 处" % n)
