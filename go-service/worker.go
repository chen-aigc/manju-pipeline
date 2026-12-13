package main

import (
	"context"
	"fmt"
	"os/exec"
	"strings"
	"time"
)

// maxCapture 限制单次任务保存的输出大小：一集任务可能刷屏几 MB，
// 全存内存会撑爆；保留尾部（错误通常在最后）。
const maxCapture = 64 * 1024

// Server 把 Store + worker 池 + HTTP 处理器绑在一起。
type Server struct {
	store   *Store
	queue   chan string
	worker  int
	done    chan struct{}
	vdb     *VDB     // 向量检索（--vdb 未指定时为 nil）
	token   string   // 非空时所有接口（/health 除外）要求 X-Manju-Token
	metrics *Metrics // 计数器（/metrics 与请求日志用）
}

func NewServer(store *Store, workers int) *Server {
	if workers < 1 {
		workers = 1
	}
	return &Server{
		store:   store,
		queue:   make(chan string, 1024),
		worker:  workers,
		done:    make(chan struct{}),
		metrics: NewMetrics(),
	}
}

// Start 起 N 个常驻 goroutine 消费队列。
// 用固定的 worker 数而不是「每个任务一个 goroutine」：
// 任务是跑模型/ffmpeg 这类重活，并发数必须可控，否则机器会被打爆。
func (s *Server) Start() {
	for i := 0; i < s.worker; i++ {
		go s.loop(i)
	}
}

func (s *Server) loop(n int) {
	for id := range s.queue {
		s.runOne(id)
	}
}

func tail(s string, n int) string {
	if len(s) <= n {
		return s
	}
	return "...(截断)..." + s[len(s)-n:]
}

// runOne 执行一个任务：超时用 context 控制，取消由 cancel 句柄触发。
func (s *Server) runOne(id string) {
	job, ok := s.store.Get(id)
	if !ok || job.Status != StatusQueued {
		return
	}
	timeout := time.Duration(job.TimeoutSec) * time.Second
	if timeout <= 0 {
		timeout = time.Hour
	}
	ctx, cancel := context.WithTimeout(context.Background(), timeout)
	defer cancel()

	if len(job.Argv) == 0 {
		s.store.Finish(id, StatusFailed, -1, "", "", "argv 为空")
		return
	}

	cmd := exec.CommandContext(ctx, job.Argv[0], job.Argv[1:]...)
	if job.Cwd != "" {
		cmd.Dir = job.Cwd
	}
	var out, errb strings.Builder
	cmd.Stdout = &out
	cmd.Stderr = &errb

	s.store.MarkRunning(id, cancel)
	err := cmd.Run()

	stdout, stderr := tail(out.String(), maxCapture), tail(errb.String(), maxCapture)
	exitCode := 0
	if err != nil {
		if ee, ok := err.(*exec.ExitError); ok {
			exitCode = ee.ExitCode()
		} else {
			exitCode = -1
		}
	}
	switch {
	case ctx.Err() == context.DeadlineExceeded:
		s.bumpResult(StatusFailed)
		s.store.Finish(id, StatusFailed, exitCode, stdout, stderr,
			fmt.Sprintf("超时（%ds）", job.TimeoutSec))
	case ctx.Err() == context.Canceled:
		s.bumpResult(StatusCancelled)
		s.store.Finish(id, StatusCancelled, exitCode, stdout, stderr, "cancelled")
	case err != nil:
		s.bumpResult(StatusFailed)
		s.store.Finish(id, StatusFailed, exitCode, stdout, stderr, err.Error())
	default:
		s.bumpResult(StatusSucceeded)
		s.store.Finish(id, StatusSucceeded, 0, stdout, stderr, "")
	}
}

// Enqueue 把任务放进队列（HTTP 层调用）。
func (s *Server) Enqueue(id string) {
	s.queue <- id
}

// bumpResult 汇总任务终态计数（/metrics 用）。
func (s *Server) bumpResult(status string) {
	if s.metrics == nil {
		return
	}
	switch status {
	case StatusSucceeded:
		s.metrics.JobsSucceeded.Add(1)
	case StatusFailed:
		s.metrics.JobsFailed.Add(1)
	case StatusCancelled:
		s.metrics.JobsCancelled.Add(1)
	}
}
