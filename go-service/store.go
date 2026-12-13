package main

import (
	"crypto/rand"
	"encoding/hex"
	"sync"
	"time"
)

// Job 状态：queued → running → succeeded / failed / cancelled
const (
	StatusQueued    = "queued"
	StatusRunning   = "running"
	StatusSucceeded = "succeeded"
	StatusFailed    = "failed"
	StatusCancelled = "cancelled"
)

// Job 是一次任务提交。Argv 是要执行的完整命令（不带 shell），
// Cwd 决定相对路径的基准目录。
type Job struct {
	ID         string    `json:"id"`
	Name       string    `json:"name"`
	Argv       []string  `json:"argv"`
	Cwd        string    `json:"cwd"`
	TimeoutSec int       `json:"timeout_sec"`
	IdemKey    string    `json:"idem_key,omitempty"`
	Status     string    `json:"status"`
	ExitCode   int       `json:"exit_code"`
	Stdout     string    `json:"stdout"`
	Stderr     string    `json:"stderr"`
	Error      string    `json:"error,omitempty"`
	CreatedAt  time.Time `json:"created_at"`
	StartedAt  time.Time `json:"started_at,omitempty"`
	FinishedAt time.Time `json:"finished_at,omitempty"`

	cancel func()
}

// Store 是内存里的任务表。用一把锁而不是分片锁：
// 任务量级是「每集几十个」，不是百万级，简单正确优先。
type Store struct {
	mu      sync.Mutex
	jobs    map[string]*Job
	byIdem  map[string]string // idem_key → job id（幂等提交）
	counter int
	path    string // state.json 路径；空字符串表示不持久化
}

func NewStore(path ...string) *Store {
	p := ""
	if len(path) > 0 {
		p = path[0]
	}
	return &Store{jobs: make(map[string]*Job), byIdem: make(map[string]string), path: p}
}

func newID() string {
	b := make([]byte, 6)
	if _, err := rand.Read(b); err != nil {
		return hex.EncodeToString([]byte(time.Now().Format("150405.000000")))
	}
	return hex.EncodeToString(b)
}

// Submit 入队；同一 idem_key 且原任务未失败时直接返回原任务 id（幂等）。
func (s *Store) Submit(j *Job) (string, bool) {
	s.mu.Lock()
	if j.IdemKey != "" {
		if id, ok := s.byIdem[j.IdemKey]; ok {
			if old, ok2 := s.jobs[id]; ok2 && old.Status != StatusFailed {
				s.mu.Unlock()
				return id, false
			}
		}
	}
	j.ID = newID()
	j.CreatedAt = time.Now()
	j.Status = StatusQueued
	s.jobs[j.ID] = j
	if j.IdemKey != "" {
		s.byIdem[j.IdemKey] = j.ID
	}
	s.counter++
	s.mu.Unlock()
	_ = s.Save()
	return j.ID, true
}

func (s *Store) Get(id string) (*Job, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	j, ok := s.jobs[id]
	return j, ok
}

// List 返回快照（拷贝），避免调用方读到正在被 worker 改的字段。
func (s *Store) List(status string) []Job {
	s.mu.Lock()
	defer s.mu.Unlock()
	out := make([]Job, 0, len(s.jobs))
	for _, j := range s.jobs {
		if status != "" && j.Status != status {
			continue
		}
		out = append(out, *j)
	}
	return out
}

// MarkRunning 标记开始执行并保存 cancel 句柄（供 DELETE /jobs/{id} 用）。
func (s *Store) MarkRunning(id string, cancel func()) {
	s.mu.Lock()
	if j, ok := s.jobs[id]; ok {
		j.Status = StatusRunning
		j.StartedAt = time.Now()
		j.cancel = cancel
	}
	s.mu.Unlock()
	_ = s.Save()
}

// Finish 记录终态。
func (s *Store) Finish(id string, status string, exitCode int, stdout, stderr, errMsg string) {
	s.mu.Lock()
	if j, ok := s.jobs[id]; ok {
		j.Status = status
		j.ExitCode = exitCode
		j.Stdout = stdout
		j.Stderr = stderr
		j.Error = errMsg
		j.FinishedAt = time.Now()
		j.cancel = nil
	}
	s.mu.Unlock()
	_ = s.Save()
}

// Cancel 取消排队中或运行中的任务；返回是否真的取消了。
func (s *Store) Cancel(id string) bool {
	s.mu.Lock()
	j, ok := s.jobs[id]
	var cancel func()
	status := ""
	if ok {
		cancel = j.cancel
		status = j.Status
	}
	s.mu.Unlock()
	if !ok {
		return false
	}
	if status == StatusQueued {
		s.Finish(id, StatusCancelled, -1, "", "", "cancelled before start")
		return true
	}
	if status == StatusRunning && cancel != nil {
		cancel()
		s.Finish(id, StatusCancelled, -1, "", "", "cancelled while running")
		return true
	}
	return false
}

// Counts 给 /health 用。
func (s *Store) Counts() (queued, running int) {
	s.mu.Lock()
	defer s.mu.Unlock()
	for _, j := range s.jobs {
		switch j.Status {
		case StatusQueued:
			queued++
		case StatusRunning:
			running++
		}
	}
	return
}
