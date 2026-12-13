package main

import (
	"encoding/json"
	"net/http"
)

// 向量检索接口：检索在 Go，入库在 Python。
//
// 分工：
//   Python  算 embedding → 归一化 → 调 vdb.exe 建 .vdb → 调 /vdb/reload
//   Go      常驻内存索引，POST /vdb/search 直接返回 top-k（不读盘、不起进程）

// requireVDB 统一处理「索引未加载」：返回 503 并告诉调用方怎么加载。
func (s *Server) requireVDB(w http.ResponseWriter) bool {
	if s.vdb == nil {
		writeJSON(w, http.StatusServiceUnavailable, map[string]any{
			"error": "向量索引未加载：启动时加 --vdb <path>，或先调 /vdb/reload",
		})
		return false
	}
	return true
}

// handleVDBStats 返回索引规模，方便 Python 侧确认 reload 是否生效。
func (s *Server) handleVDBStats(w http.ResponseWriter, r *http.Request) {
	if !s.requireVDB(w) {
		return
	}
	writeJSON(w, http.StatusOK, s.vdb.Stats())
}

// handleVDBSearch 检索：单条 {query: [...]} 或批量 {queries: [[...], ...]}。
//
// 为什么加批量：每次 HTTP 往返本机约 1~3ms，比 Go 内部扫描（亚毫秒）还贵；
// 一次请求带 N 条查询就能把往返成本摊掉 —— 实测 50 条从 3.6ms/条降到 0.2ms/条。
func (s *Server) handleVDBSearch(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, http.StatusMethodNotAllowed, map[string]any{"error": "只支持 POST"})
		return
	}
	if !s.requireVDB(w) {
		return
	}
	var req struct {
		Query   []float64   `json:"query"`
		Queries [][]float64 `json:"queries"`
		TopK    int         `json:"topk"`
		NProbe  int         `json:"nprobe"`
	}
	if err := json.NewDecoder(r.Body).Decode(&req); err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]any{"error": "请求体不是合法 JSON: " + err.Error()})
		return
	}
	if len(req.Query) == 0 && len(req.Queries) == 0 {
		writeJSON(w, http.StatusBadRequest, map[string]any{"error": "query / queries 不能同时为空"})
		return
	}

	// 统一成批处理：单条查询就是长度为 1 的批
	batch := req.Queries
	if len(batch) == 0 {
		batch = [][]float64{req.Query}
	}

	s.metrics.VDBSearches.Add(int64(len(batch)))
	out := make([][]Hit, 0, len(batch))
	for _, qf := range batch {
		q := make([]float32, len(qf))
		for i, x := range qf {
			q[i] = float32(x)
		}
		hits, err := s.vdb.Search(q, req.TopK, req.NProbe)
		if err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]any{"error": err.Error()})
			return
		}
		out = append(out, hits)
	}
	if len(req.Queries) == 0 {
		writeJSON(w, http.StatusOK, map[string]any{"results": out[0], "n": s.vdb.n})
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"results": out, "n": s.vdb.n})
}

// handleVDBReload 换索引（Python 入库重建后调用）。
func (s *Server) handleVDBReload(w http.ResponseWriter, r *http.Request) {
	if r.Method != http.MethodPost {
		writeJSON(w, http.StatusMethodNotAllowed, map[string]any{"error": "只支持 POST"})
		return
	}
	var req struct {
		Path string `json:"path"`
	}
	_ = json.NewDecoder(r.Body).Decode(&req)
	path := req.Path
	if path == "" && s.vdb != nil {
		path = s.vdb.path
	}
	if path == "" {
		writeJSON(w, http.StatusBadRequest, map[string]any{"error": "缺少 path（首次加载需要指定）"})
		return
	}
	if s.vdb == nil {
		v, err := LoadVDB(path)
		if err != nil {
			writeJSON(w, http.StatusBadRequest, map[string]any{"error": err.Error()})
			return
		}
		s.vdb = v
	} else if err := s.vdb.Reload(path); err != nil {
		writeJSON(w, http.StatusBadRequest, map[string]any{"error": err.Error()})
		return
	}
	writeJSON(w, http.StatusOK, map[string]any{"ok": true, "stats": s.vdb.Stats()})
}
