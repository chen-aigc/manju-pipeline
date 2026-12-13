package main

import (
	"encoding/json"
	"os"
	"path/filepath"
	"sort"
	"time"
)

// 状态持久化：把任务表写成 state.json，进程重启后还能知道「上次跑到哪」。
//
// 为什么需要：
//   Go 服务重启（升级、崩了、手动 kill）后，内存里的任务全丢；
//   对管线来说这意味着「这一集的进度没了」。持久化之后：
//     · 排队中的任务重启后自动重新入队（幂等 key 保证不会重复跑）
//     · 运行中的任务标记为失败（子进程已随父进程一起没了，谎称成功更糟）
//     · 已完成的任务保留，供 Python 侧查结果
//
// 写入策略：每次状态变化都整表原子写（temp + fsync + rename）。
//   任务表很小（每集几十个），整写比增量日志简单，也不会出现半截文件。

type persistedState struct {
	Version int    `json:"version"`
	SavedAt string `json:"saved_at"`
	Jobs    []*Job `json:"jobs"`
}

// snapshotLocked 在持锁状态下复制一份任务表；调用方负责解锁。
// 复制而不是直接序列化：写盘可能慢，不能让 worker 等 IO。
func (s *Store) snapshotLocked() persistedState {
	jobs := make([]*Job, 0, len(s.jobs))
	for _, j := range s.jobs {
		cp := *j // 拷贝一层，避免写盘期间被 worker 改字段
		cp.cancel = nil
		jobs = append(jobs, &cp)
	}
	sort.Slice(jobs, func(a, b int) bool { return jobs[a].CreatedAt.Before(jobs[b].CreatedAt) })
	return persistedState{Version: 1, SavedAt: time.Now().Format(time.RFC3339), Jobs: jobs}
}

// Save 原子写：先写临时文件并 fsync，再 rename 覆盖。
// rename 在同一分区上是原子的，所以任何时刻读到的都是完整 JSON。
func (s *Store) Save() error {
	if s.path == "" {
		return nil
	}
	s.mu.Lock()
	payload := s.snapshotLocked()
	s.mu.Unlock()

	data, err := json.MarshalIndent(payload, "", "  ")
	if err != nil {
		return err
	}
	dir := filepath.Dir(s.path)
	if dir != "" && dir != "." {
		_ = os.MkdirAll(dir, 0o755)
	}
	tmp, err := os.CreateTemp(dir, ".state-*.json")
	if err != nil {
		return err
	}
	tmpName := tmp.Name()
	defer os.Remove(tmpName) // rename 成功后这里删不到，无副作用

	if _, err = tmp.Write(data); err == nil {
		err = tmp.Sync()
	}
	tmp.Close()
	if err != nil {
		return err
	}
	return os.Rename(tmpName, s.path)
}

// Load 启动时恢复：读 state.json，把任务放回 Store，并做「重启后修正」。
// 返回需要重新入队的 queued 任务 id（运行中的已经改成 failed）。
func (s *Store) Load() (queued []string, err error) {
	if s.path == "" {
		return nil, nil
	}
	raw, err := os.ReadFile(s.path)
	if err != nil {
		if os.IsNotExist(err) {
			return nil, nil // 第一次启动，正常
		}
		return nil, err
	}
	var st persistedState
	if err := json.Unmarshal(raw, &st); err != nil {
		return nil, err
	}

	s.mu.Lock()
	defer s.mu.Unlock()
	for _, j := range st.Jobs {
		if j == nil || j.ID == "" {
			continue
		}
		j.cancel = nil
		switch j.Status {
		case StatusRunning:
			// 进程重启 = 子进程已经不在了；标 failed 而不是假装还在跑
			j.Status = StatusFailed
			j.ExitCode = -1
			j.Error = "服务重启，执行中断"
			j.FinishedAt = time.Now()
		case StatusQueued:
			queued = append(queued, j.ID)
		}
		s.jobs[j.ID] = j
		if j.IdemKey != "" {
			s.byIdem[j.IdemKey] = j.ID
		}
	}
	return queued, nil
}

// QueuedIDs 返回所有排队中的任务（恢复后重新入队用）。
func (s *Store) QueuedIDs() []string {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]string, 0)
	for id, j := range s.jobs {
		if j.Status == StatusQueued {
			out = append(out, id)
		}
	}
	return out
}
