package main

import (
	"context"
	"encoding/json"
	"net/http"
	"sync/atomic"
	"time"
)

// 观测性：计数器 + 请求日志 + trace id。
//
// 为什么不上 Prometheus：
//   单机服务、一个 Grafana 都没有，引 Prometheus 客户端只是多一个依赖；
//   先把「请求量/失败量/延迟/队列深度」以 JSON 暴露出来，脚本和人都能读。
//   真要接监控时，/metrics 的字段名已经对齐了 Prometheus 的命名习惯。
//
// trace：
//   每个请求分配（或沿用）X-Trace-Id；Python 侧提交任务时用 job.id 当 trace id，
//   这样一次「提交 → 执行 → 检索」在 Go 日志里能串起来。

type Metrics struct {
	StartUnix        int64
	RequestsTotal    atomic.Int64
	RequestsFailed   atomic.Int64
	JobsSubmitted    atomic.Int64
	JobsSucceeded    atomic.Int64
	JobsFailed       atomic.Int64
	JobsCancelled    atomic.Int64
	VDBSearches      atomic.Int64
	VDBReloads       atomic.Int64
	AuthFailures     atomic.Int64
	RequestDurMicros atomic.Int64
}

// NewMetrics 初始化计数器（启动时间用于算 uptime）。
func NewMetrics() *Metrics {
	return &Metrics{StartUnix: time.Now().Unix()}
}

// snapshot 把计数器 + 队列状态 + 向量库信息拍成一份快照（/metrics 的返回体）。
func (m *Metrics) snapshot(srv *Server) map[string]any {
	queued, running := srv.store.Counts()
	reqs := m.RequestsTotal.Load()
	avg := int64(0)
	if reqs > 0 {
		avg = m.RequestDurMicros.Load() / reqs
	}
	out := map[string]any{
		"uptime_sec":      time.Now().Unix() - m.StartUnix,
		"requests_total":  reqs,
		"requests_failed": m.RequestsFailed.Load(),
		"request_avg_ms":  float64(avg) / 1000.0,
		"jobs_submitted":  m.JobsSubmitted.Load(),
		"jobs_succeeded":  m.JobsSucceeded.Load(),
		"jobs_failed":     m.JobsFailed.Load(),
		"jobs_cancelled":  m.JobsCancelled.Load(),
		"jobs_queued":     queued,
		"jobs_running":    running,
		"workers":         srv.worker,
		"vdb_searches":    m.VDBSearches.Load(),
		"vdb_reloads":     m.VDBReloads.Load(),
		"auth_failures":   m.AuthFailures.Load(),
	}
	if srv.vdb != nil {
		out["vdb"] = srv.vdb.Stats()
	} else {
		out["vdb"] = nil
	}
	return out
}

type ctxKey string

const traceKey ctxKey = "trace_id"

// traceIDFrom 沿用调用方传来的 trace（Python 用 job.id），没有就生成时间戳。
func traceIDFrom(r *http.Request) string {
	if v := r.Header.Get("X-Trace-Id"); v != "" {
		return v
	}
	return time.Now().Format("150405.000000")
}

// observabilityMiddleware 包住所有接口：分配 trace id、计数、记录耗时、写结构化日志。
func (s *Server) observabilityMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		t0 := time.Now()
		trace := traceIDFrom(r)
		ctx := context.WithValue(r.Context(), traceKey, trace)
		rec := &statusRecorder{ResponseWriter: w, status: 200}
		next.ServeHTTP(rec, r.WithContext(ctx))

		ms := float64(time.Since(t0).Microseconds()) / 1000.0
		s.metrics.RequestsTotal.Add(1)
		s.metrics.RequestDurMicros.Add(time.Since(t0).Microseconds())
		if rec.status >= 400 {
			s.metrics.RequestsFailed.Add(1)
		}
		if rec.status == http.StatusUnauthorized {
			s.metrics.AuthFailures.Add(1)
		}
		// 一行一个 JSON：便于 grep trace id，也能直接喂给日志系统
		line, _ := json.Marshal(map[string]any{
			"ts": time.Now().Format(time.RFC3339), "trace": trace,
			"method": r.Method, "path": r.URL.Path, "status": rec.status,
			"ms": ms,
		})
		println(string(line))
	})
}

// statusRecorder 记录响应码（默认 200），不改写响应体。
type statusRecorder struct {
	http.ResponseWriter
	status int
}

// WriteHeader 记录响应码（默认 200），不改写响应内容。
func (r *statusRecorder) WriteHeader(code int) {
	r.status = code
	r.ResponseWriter.WriteHeader(code)
}

// handleMetrics 给脚本/人看的指标快照。
func (s *Server) handleMetrics(w http.ResponseWriter, r *http.Request) {
	writeJSON(w, http.StatusOK, s.metrics.snapshot(s))
}
