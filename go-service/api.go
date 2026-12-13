package main

import (
	"encoding/json"
	"net/http"
	"strings"
)

// handleHealth 给 Python 侧做就绪探测：返回 worker 数和队列状态。
func (s *Server) handleHealth(w http.ResponseWriter, r *http.Request) {
	queued, running := s.store.Counts()
	writeJSON(w, http.StatusOK, map[string]any{
		"ok":      true,
		"workers": s.worker,
		"queued":  queued,
		"running": running,
	})
}

// handleJobs 处理 /jobs：GET 列表、POST 提交。
// 提交格式 {name, argv:[...], cwd, timeout_sec, idem_key}
func (s *Server) handleJobs(w http.ResponseWriter, r *http.Request) {
	switch r.Method {
	case http.MethodGet:
		status := r.URL.Query().Get("status")
		writeJSON(w, http.StatusOK, map[string]any{"jobs": s.store.List(status)})
	case http.MethodPost:
		var req struct {
			Name       string   `json:"name"`
			Argv       []string `json:"argv"`
			Cwd        string   `json:"cwd"`
			TimeoutSec int      `json:"timeout_sec"`
			IdemKey    string   `json:"idem_key"`
		}
		if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]any{"error": "请求体不是合法 JSON: " + err.Error()})
			return
		}
		if len(req.Argv) == 0 {
			writeJSON(w, http.StatusBadRequest, map[string]any{"error": "argv 不能为空"})
			return
		}
		job := &Job{
			Name:       req.Name,
			Argv:       req.Argv,
			Cwd:        req.Cwd,
			TimeoutSec: req.TimeoutSec,
			IdemKey:    req.IdemKey,
		}
		id, created := s.store.Submit(job)
		if created {
			s.metrics.JobsSubmitted.Add(1)
			s.Enqueue(id)
		}
		writeJSON(w, http.StatusOK, map[string]any{"id": id, "created": created})
	default:
		writeJSON(w, http.StatusMethodNotAllowed, map[string]any{"error": "只支持 GET / POST"})
	}
}

// handleJob 处理 /jobs/{id}：GET 查状态、DELETE 取消。
func (s *Server) handleJob(w http.ResponseWriter, r *http.Request) {
	id := strings.TrimPrefix(r.URL.Path, "/jobs/")
	if id == "" {
		writeJSON(w, http.StatusBadRequest, map[string]any{"error": "缺少任务 id"})
		return
	}
	switch r.Method {
	case http.MethodGet:
		job, ok := s.store.Get(id)
		if !ok {
			writeJSON(w, http.StatusNotFound, map[string]any{"error": "任务不存在"})
			return
		}
		writeJSON(w, http.StatusOK, job)
	case http.MethodDelete:
		if !s.store.Cancel(id) {
			writeJSON(w, http.StatusConflict, map[string]any{"error": "任务不存在或已结束"})
			return
		}
		writeJSON(w, http.StatusOK, map[string]any{"cancelled": true})
	default:
		writeJSON(w, http.StatusMethodNotAllowed, map[string]any{"error": "只支持 GET / DELETE"})
	}
}

func writeJSON(w http.ResponseWriter, code int, v any) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(code)
	_ = json.NewEncoder(w).Encode(v)
}
