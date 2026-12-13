package main

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

// 观测性测试：请求计数、401 计数、trace 头透传、/metrics 输出。
func TestObservabilityMiddleware(t *testing.T) {
	srv := NewServer(NewStore(), 1)
	srv.token = "t0k"
	inner := http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		writeJSON(w, http.StatusOK, map[string]any{"ok": true})
	})
	h := srv.observabilityMiddleware(srv.authMiddleware(inner))

	// 1) 不带 token → 401
	req := httptest.NewRequest("GET", "/vdb/stats", nil)
	req.Header.Set("X-Trace-Id", "trace-abc")
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	if rec.Code != http.StatusUnauthorized {
		t.Fatalf("应为 401，实际 %d", rec.Code)
	}

	// 2) 带 token → 200
	req2 := httptest.NewRequest("GET", "/vdb/stats", nil)
	req2.Header.Set("X-Manju-Token", "t0k")
	rec2 := httptest.NewRecorder()
	h.ServeHTTP(rec2, req2)
	if rec2.Code != http.StatusOK {
		t.Fatalf("应为 200，实际 %d", rec2.Code)
	}

	m := srv.metrics
	if m.RequestsTotal.Load() != 2 {
		t.Fatalf("requests_total 应为 2，实际 %d", m.RequestsTotal.Load())
	}
	if m.RequestsFailed.Load() != 1 {
		t.Fatalf("requests_failed 应为 1，实际 %d", m.RequestsFailed.Load())
	}
	if m.AuthFailures.Load() != 1 {
		t.Fatalf("auth_failures 应为 1，实际 %d", m.AuthFailures.Load())
	}
}

func TestMetricsSnapshot(t *testing.T) {
	srv := NewServer(NewStore(), 2)
	srv.metrics.RequestsTotal.Add(3)
	srv.metrics.JobsSubmitted.Add(2)
	srv.metrics.VDBSearches.Add(5)

	rec := httptest.NewRecorder()
	srv.handleMetrics(rec, httptest.NewRequest("GET", "/metrics", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("应为 200，实际 %d", rec.Code)
	}
	var out map[string]any
	if err := json.Unmarshal(rec.Body.Bytes(), &out); err != nil {
		t.Fatalf("返回不是 JSON: %v", err)
	}
	for _, k := range []string{"requests_total", "jobs_submitted", "vdb_searches",
		"workers", "jobs_queued", "uptime_sec"} {
		if _, ok := out[k]; !ok {
			t.Fatalf("/metrics 缺字段 %s，实际 %v", k, out)
		}
	}
	if out["workers"].(float64) != 2 {
		t.Fatalf("workers 应为 2，实际 %v", out["workers"])
	}
}

func TestMetricsServedWithoutToken(t *testing.T) {
	// /metrics 与 /health 一样免鉴权：监控探针不该需要业务 token
	srv := NewServer(NewStore(), 1)
	srv.token = "secret"
	h := srv.authMiddleware(http.HandlerFunc(srv.handleMetrics))
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest("GET", "/metrics", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("/metrics 应免鉴权，实际 %d %s", rec.Code, strings.TrimSpace(rec.Body.String()))
	}
}
