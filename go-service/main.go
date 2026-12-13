// Package main 是「服务层」的 Go 实现：任务队列 + worker 池 + HTTP 接口。
//
// 为什么单独拆一个进程：
//
//	Python 侧擅长编排（调模型、写 prompt、跑插件），但「并发调度 / 超时 / 取消 /
//	子进程生命周期」这些事在 Python 里要自己维护线程池和信号处理，容易出错。
//	Go 天生适合这类「管进程」的活：goroutine + context 取消 + 单文件部署。
//
// 边界（刻意保持窄）：
//
//	· 本服务不碰业务逻辑，只负责「按顺序/并发地跑命令，并报告结果」
//	· Python 通过 HTTP 提交任务，命令里可以是 python -m manju.core...
//	· 状态默认放内存；进程重启丢任务（下一步再加 state.json 持久化）
package main

import (
	"flag"
	"fmt"
	"log"
	"net/http"
	"os"
	"time"
)

func main() {
	addr := flag.String("addr", "127.0.0.1:8600", "监听地址")
	workers := flag.Int("workers", 4, "并发 worker 数")
	flag.Parse()

	store := NewStore()
	srv := NewServer(store, *workers)
	srv.Start()

	mux := http.NewServeMux()
	mux.HandleFunc("/health", srv.handleHealth)
	mux.HandleFunc("/jobs", srv.handleJobs)
	mux.HandleFunc("/jobs/", srv.handleJob)

	httpSrv := &http.Server{
		Addr:              *addr,
		Handler:           mux,
		ReadHeaderTimeout: 5 * time.Second,
	}
	fmt.Printf("[go-service] listening on http://%s (workers=%d)\n", *addr, *workers)
	if err := httpSrv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
		log.Fatalf("[go-service] %v", err)
		os.Exit(1)
	}
}
