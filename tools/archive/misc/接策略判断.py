# -*- coding: utf-8 -*-
"""把回滚策略接进 rollback_guard 和 API。"""
import io
import sys

sys.stdout.reconfigure(encoding='utf-8')

changes = []

# ============ 1. rollback_guard.py：加策略参数 ============
P1 = r'D:\deepseek文件区\manju\src\manju\core\rollback_guard.py'
t1 = io.open(P1, encoding='utf-8').read()

# 1a. CheckResult 加 policy 字段
OLD_CR = '''class CheckResult:
    def __init__(self):
        self.blockers: List[Dict] = []
        self.warnings: List[Dict] = []
        self.info: Dict = {}
        self.skip = False
        self.skip_reason = ""'''
NEW_CR = '''class CheckResult:
    def __init__(self):
        self.blockers: List[Dict] = []
        self.warnings: List[Dict] = []
        self.info: Dict = {}
        self.skip = False
        self.skip_reason = ""
        self.policy = ""            # 生效的策略
        self.job_running = False    # 是否有任务在跑（供 API 决定怎么处理）'''
if OLD_CR in t1:
    t1 = t1.replace(OLD_CR, NEW_CR, 1)
    changes.append("CheckResult 加 policy/job_running")

# 1b. to_dict 带上
OLD_TD = '''    def to_dict(self):
        return {
            "ok": self.ok,
            "blockers": self.blockers,
            "warnings": self.warnings,
            "info": self.info,
            "skip": self.skip,
            "skip_reason": self.skip_reason,
        }'''
NEW_TD = '''    def to_dict(self):
        return {
            "ok": self.ok,
            "blockers": self.blockers,
            "warnings": self.warnings,
            "info": self.info,
            "skip": self.skip,
            "skip_reason": self.skip_reason,
            "policy": self.policy,
            "job_running": self.job_running,
        }'''
if OLD_TD in t1:
    t1 = t1.replace(OLD_TD, NEW_TD, 1)
    changes.append("to_dict 加 policy/job_running")

# 1c. 给三个 check 函数加 policy 参数
OLD_SIG1 = '''def check_script_rollback(file_versions, version_id):'''
NEW_SIG1 = '''def check_script_rollback(file_versions, version_id, policy="block"):'''
if OLD_SIG1 in t1:
    t1 = t1.replace(OLD_SIG1, NEW_SIG1, 1)
    changes.append("script 签名加 policy")

OLD_SIG2 = '''def check_shot_restore(shot_versions, shot_id, version, target_path=None):'''
NEW_SIG2 = '''def check_shot_restore(shot_versions, shot_id, version, target_path=None,
                       policy="block"):'''
if OLD_SIG2 in t1:
    t1 = t1.replace(OLD_SIG2, NEW_SIG2, 1)
    changes.append("shot 签名加 policy")

OLD_SIG3 = '''def check_snapshot_restore(snapshot_manifest, chapter_dir):'''
NEW_SIG3 = '''def check_snapshot_restore(snapshot_manifest, chapter_dir,
                           policy="block"):'''
if OLD_SIG3 in t1:
    t1 = t1.replace(OLD_SIG3, NEW_SIG3, 1)
    changes.append("snapshot 签名加 policy")

# 1d. 三个 check 的 r = CheckResult() 后记录 policy
OLD_INIT = '''    r = CheckResult()

    # 1. 版本存在
    v = file_versions.get(version_id)'''
NEW_INIT = '''    r = CheckResult()
    r.policy = policy

    # 1. 版本存在
    v = file_versions.get(version_id)'''
if OLD_INIT in t1:
    t1 = t1.replace(OLD_INIT, NEW_INIT, 1)
    changes.append("script 记录 policy")

OLD_INIT2 = '''    r = CheckResult()

    # 1. 版本存在
    versions = shot_versions.list(shot_id)'''
NEW_INIT2 = '''    r = CheckResult()
    r.policy = policy

    # 1. 版本存在
    versions = shot_versions.list(shot_id)'''
if OLD_INIT2 in t1:
    t1 = t1.replace(OLD_INIT2, NEW_INIT2, 1)
    changes.append("shot 记录 policy")

OLD_INIT3 = '''    r = CheckResult()

    if not snapshot_manifest:'''
NEW_INIT3 = '''    r = CheckResult()
    r.policy = policy

    if not snapshot_manifest:'''
if OLD_INIT3 in t1:
    t1 = t1.replace(OLD_INIT3, NEW_INIT3, 1)
    changes.append("snapshot 记录 policy")

# 1e. 三处任务检查按 policy 分流
OLD_J1 = '''    # 3. 任务运行中（必须最先检查，不能因为"内容相同"就跳过）
    running = _running_jobs()
    if running:
        r.block("job_running",
                "%s，请先等待完成或取消后再回滚" % _running_desc(),
                count=len(running), jobs=running[:5])
        return r'''
NEW_J1 = '''    # 3. 任务运行中（按策略处理）
    running = _running_jobs()
    if running:
        r.job_running = True
        r.info["running_jobs"] = running[:5]
        r.info["running_desc"] = _running_desc()

        if policy == "block":
            r.block("job_running",
                    "%s，请先等待完成或取消后再回滚" % _running_desc(),
                    count=len(running), jobs=running[:5],
                    hint="可用策略：wait（排队等待）/ cancel（先取消）/ force（强制）")
            return r
        elif policy == "wait":
            r.warn("will_wait",
                   "%s，回滚会排队，等任务完成后自动执行" % _running_desc(),
                   count=len(running))
        elif policy == "cancel":
            r.warn("will_cancel",
                   "%s，回滚前会先取消这些任务" % _running_desc(),
                   count=len(running))
        elif policy == "force":
            r.warn("forcing",
                   "%s，但已选择强制回滚（任务可能读到不一致的数据）"
                   % _running_desc(), count=len(running))
        else:
            # 未知策略按 block 处理
            r.block("job_running",
                    "%s，未知策略 %r，已按阻断处理"
                    % (_running_desc(), policy), count=len(running))
            return r'''
if OLD_J1 in t1:
    t1 = t1.replace(OLD_J1, NEW_J1, 1)
    changes.append("script 任务检查按策略")

OLD_J2 = '''    # 2. 任务运行中（必须早于"内容相同"的跳过判断）
    running = _running_jobs()
    if running:
        r.block("job_running",
                "%s，请先等待完成或取消" % _running_desc(),
                count=len(running), jobs=running[:5])
        return r'''
NEW_J2 = '''    # 2. 任务运行中（按策略处理）
    running = _running_jobs()
    if running:
        r.job_running = True
        r.info["running_jobs"] = running[:5]
        r.info["running_desc"] = _running_desc()

        if policy == "block":
            r.block("job_running",
                    "%s，请先等待完成或取消" % _running_desc(),
                    count=len(running), jobs=running[:5],
                    hint="可用策略：wait / cancel / force")
            return r
        elif policy == "wait":
            r.warn("will_wait", "%s，还原会排队" % _running_desc(),
                   count=len(running))
        elif policy == "cancel":
            r.warn("will_cancel", "%s，还原前会先取消" % _running_desc(),
                   count=len(running))
        elif policy == "force":
            r.warn("forcing", "%s，但已选择强制还原" % _running_desc(),
                   count=len(running))
        else:
            r.block("job_running", "%s，未知策略 %r" % (_running_desc(), policy),
                    count=len(running))
            return r'''
if OLD_J2 in t1:
    t1 = t1.replace(OLD_J2, NEW_J2, 1)
    changes.append("shot 任务检查按策略")

OLD_J3 = '''    # 1. 任务运行中（最先检查）
    running = _running_jobs()
    if running:
        r.block("job_running",
                "%s，请先等待完成或取消" % _running_desc(),
                count=len(running), jobs=running[:5])
        return r'''
NEW_J3 = '''    # 1. 任务运行中（按策略处理）
    running = _running_jobs()
    if running:
        r.job_running = True
        r.info["running_jobs"] = running[:5]
        r.info["running_desc"] = _running_desc()

        if policy == "block":
            r.block("job_running",
                    "%s，请先等待完成或取消" % _running_desc(),
                    count=len(running), jobs=running[:5],
                    hint="可用策略：wait / cancel / force")
            return r
        elif policy == "wait":
            r.warn("will_wait", "%s，还原会排队" % _running_desc(),
                   count=len(running))
        elif policy == "cancel":
            r.warn("will_cancel", "%s，还原前会先取消" % _running_desc(),
                   count=len(running))
        elif policy == "force":
            r.warn("forcing", "%s，但已选择强制还原" % _running_desc(),
                   count=len(running))
        else:
            r.block("job_running", "%s，未知策略 %r" % (_running_desc(), policy),
                    count=len(running))
            return r'''
if OLD_J3 in t1:
    t1 = t1.replace(OLD_J3, NEW_J3, 1)
    changes.append("snapshot 任务检查按策略")

# 1f. RollbackGuard 加 policy 参数
OLD_G = '''class RollbackGuard:
    """回滚判断的统一入口。"""

    @staticmethod
    def script(chapter_dir, version_id):
        from .versioning import FileVersions
        fv = FileVersions(Path(chapter_dir) / "script.json")
        return check_script_rollback(fv, version_id)

    @staticmethod
    def shot(chapter_dir, shot_id, version, kind="image"):
        from .versioning import ShotVersions
        sv = ShotVersions(chapter_dir, kind=kind)
        d = Path(chapter_dir) / ("images" if kind == "image" else "videos")
        ext = ".png" if kind == "image" else ".mp4"
        try:
            idx = int("".join(c for c in shot_id if c.isdigit()))
        except ValueError:
            idx = 0
        target = d / (("shot_%02d" % idx) + ext) if idx else None
        return check_shot_restore(sv, shot_id, version, target)

    @staticmethod
    def trash(trash_item):
        return check_trash_restore(trash_item)

    @staticmethod
    def snapshot(manifest, chapter_dir):
        return check_snapshot_restore(manifest, chapter_dir)'''

NEW_G = '''class RollbackGuard:
    """回滚判断的统一入口。

    policy 参数（可选）：
        不传时从全局 policy 管理器读取当前生效的策略。
    """

    @staticmethod
    def _policy(op, explicit=None):
        if explicit:
            return explicit
        try:
            from .rollback_policy import policy
            return policy.get(op)
        except Exception:  # noqa: BLE001
            return "block"

    @staticmethod
    def script(chapter_dir, version_id, policy=None):
        from .versioning import FileVersions
        pol = RollbackGuard._policy("script", policy)
        fv = FileVersions(Path(chapter_dir) / "script.json")
        return check_script_rollback(fv, version_id, policy=pol)

    @staticmethod
    def shot(chapter_dir, shot_id, version, kind="image", policy=None):
        from .versioning import ShotVersions
        pol = RollbackGuard._policy("shot", policy)
        sv = ShotVersions(chapter_dir, kind=kind)
        d = Path(chapter_dir) / ("images" if kind == "image" else "videos")
        ext = ".png" if kind == "image" else ".mp4"
        try:
            idx = int("".join(c for c in shot_id if c.isdigit()))
        except ValueError:
            idx = 0
        target = d / (("shot_%02d" % idx) + ext) if idx else None
        return check_shot_restore(sv, shot_id, version, target, policy=pol)

    @staticmethod
    def trash(trash_item, policy=None):
        return check_trash_restore(trash_item)

    @staticmethod
    def snapshot(manifest, chapter_dir, policy=None):
        pol = RollbackGuard._policy("snapshot", policy)
        return check_snapshot_restore(manifest, chapter_dir, policy=pol)'''

if OLD_G in t1:
    t1 = t1.replace(OLD_G, NEW_G, 1)
    changes.append("RollbackGuard 加 policy 参数")

io.open(P1, 'w', encoding='utf-8').write(t1)

print("修改:")
for c in changes:
    print("  -", c)
