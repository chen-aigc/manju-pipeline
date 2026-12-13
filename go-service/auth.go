package main

import (
	"crypto/subtle"
	"net/http"
	"strings"
)

// 鉴权：服务能执行任意命令，只要不是完全本机信任，就必须带 token。
//
// 取舍：
//
//	· 默认不要求 token（本机开发方便），启动加 -token 才强制
//	· /health 不校验：探活要能被任何进程调用
//	· 用常量时间比较：避免 token 逐字节比较的时序泄露（虽然内网风险低）
func (s *Server) authMiddleware(next http.Handler) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		// /health 与 /metrics 免鉴权：探针/监控脚本不该依赖业务 token
		if s.token == "" || r.URL.Path == "/health" || r.URL.Path == "/metrics" {
			next.ServeHTTP(w, r)
			return
		}
		got := r.Header.Get("X-Manju-Token")
		if got == "" {
			// 兼容 Bearer 写法，方便 curl 调试
			if a := r.Header.Get("Authorization"); strings.HasPrefix(a, "Bearer ") {
				got = strings.TrimPrefix(a, "Bearer ")
			}
		}
		if subtle.ConstantTimeCompare([]byte(got), []byte(s.token)) != 1 {
			writeJSON(w, http.StatusUnauthorized, map[string]any{"error": "缺少或错误的 token（X-Manju-Token）"})
			return
		}
		next.ServeHTTP(w, r)
	})
}
