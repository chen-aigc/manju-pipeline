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
	statePath := flag.String("state", "state.json", "任务状态文件（空字符串=不持久化）")
	vdbPath := flag.String("vdb", "", "向量索引路径（给 --vdb 才启用检索接口）")
	token := flag.String("token", os.Getenv("MANJU_GO_TOKEN"),
		"接口 token（默认读 MANJU_GO_TOKEN；空=不鉴权，仅限本机）")
	flag.Parse()

	store := NewStore(*statePath)
	// 恢复上次的任务表：排队中的重新入队，运行中的标失败（子进程已不在）
	if queued, err := store.Load(); err != nil {
		log.Printf("[go-service] 读取状态文件失败（按空表启动）：%v", err)
	} else if len(queued) > 0 {
		fmt.Printf("[go-service] 从 %s 恢复 %d 个排队任务\n", *statePath, len(queued))
	} else if *statePath != "" {
		fmt.Printf("[go-service] 状态文件: %s\n", *statePath)
	}

	srv := NewServer(store, *workers)
	srv.token = *token
	srv.Start()
	for _, id := range store.QueuedIDs() {
		srv.Enqueue(id)
	}

	// 向量库：启动时加载一次，之后检索走内存（Python 入库重建后调 /vdb/reload）
	if *vdbPath != "" {
		vdb, err := LoadVDB(*vdbPath)
		if err != nil {
			log.Printf("[go-service] 向量索引加载失败（检索接口不可用）：%v", err)
		} else {
			srv.vdb = vdb
			fmt.Printf("[go-service] 向量索引: %s (n=%d dim=%d k=%d)\n",
				*vdbPath, vdb.n, vdb.dim, vdb.k)
		}
	}

	mux := http.NewServeMux()
	mux.HandleFunc("/health", srv.handleHealth)
	mux.HandleFunc("/metrics", srv.handleMetrics)
	mux.HandleFunc("/jobs", srv.handleJobs)
	mux.HandleFunc("/jobs/", srv.handleJob)
	mux.HandleFunc("/vdb/stats", srv.handleVDBStats)
	mux.HandleFunc("/vdb/search", srv.handleVDBSearch)
	mux.HandleFunc("/vdb/reload", srv.handleVDBReload)

	if *token == "" {
		fmt.Println("[go-service] ⚠️ 未设置 token：接口无鉴权，仅建议监听 127.0.0.1")
	}

	httpSrv := &http.Server{
		Addr:              *addr,
		Handler:           srv.observabilityMiddleware(srv.authMiddleware(mux)),
		ReadHeaderTimeout: 5 * time.Second,
	}
	fmt.Printf("[go-service] listening on http://%s (workers=%d)\n", *addr, *workers)
	if err := httpSrv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
		log.Fatalf("[go-service] %v", err)
		os.Exit(1)
	}
}
