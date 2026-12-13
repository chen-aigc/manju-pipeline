package main

import (
	"os/exec"
	"runtime"
	"strings"
	"testing"
	"time"
)

// 这些测试只依赖本机 shell（Windows: cmd，其它: sh），不碰网络。
func shellArgv(script string) []string {
	if runtime.GOOS == "windows" {
		return []string{"cmd", "/c", script}
	}
	return []string{"sh", "-c", script}
}

func TestSubmitIdempotent(t *testing.T) {
	st := NewStore()
	id1, created1 := st.Submit(&Job{Name: "a", Argv: []string{"echo"}, IdemKey: "k1"})
	id2, created2 := st.Submit(&Job{Name: "a", Argv: []string{"echo"}, IdemKey: "k1"})
	if !created1 || created2 {
		t.Fatalf("首次应创建、二次应复用：created1=%v created2=%v", created1, created2)
	}
	if id1 != id2 {
		t.Fatalf("幂等 key 应返回同一任务 id：%s vs %s", id1, id2)
	}
}

func TestWorkerRunsCommand(t *testing.T) {
	st := NewStore()
	srv := NewServer(st, 2)
	srv.Start()
	id, _ := st.Submit(&Job{Name: "echo", Argv: shellArgv("echo hello-go"), TimeoutSec: 10})
	srv.Enqueue(id)

	deadline := time.Now().Add(10 * time.Second)
	for time.Now().Before(deadline) {
		j, _ := st.Get(id)
		if j.Status == StatusSucceeded || j.Status == StatusFailed {
			if j.Status != StatusSucceeded {
				t.Fatalf("应成功，实际 %s / %s", j.Status, j.Error)
			}
			if !strings.Contains(j.Stdout, "hello-go") {
				t.Fatalf("stdout 应包含 hello-go，实际：%q", j.Stdout)
			}
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatal("任务 10 秒内没跑完")
}

func TestWorkerTimeout(t *testing.T) {
	if runtime.GOOS == "windows" {
		if _, err := exec.LookPath("cmd"); err != nil {
			t.Skip("没有 cmd")
		}
	}
	st := NewStore()
	srv := NewServer(st, 1)
	srv.Start()
	// 睡 5 秒但超时 1 秒 → 应判失败并写「超时」
	id, _ := st.Submit(&Job{Name: "sleep", Argv: shellArgv("ping -n 6 127.0.0.1 > nul"), TimeoutSec: 1})
	srv.Enqueue(id)

	deadline := time.Now().Add(15 * time.Second)
	for time.Now().Before(deadline) {
		j, _ := st.Get(id)
		if j.Status == StatusFailed || j.Status == StatusSucceeded || j.Status == StatusCancelled {
			if j.Status != StatusFailed {
				t.Fatalf("应超时失败，实际 %s", j.Status)
			}
			if !strings.Contains(j.Error, "超时") {
				t.Fatalf("错误信息应包含超时：%q", j.Error)
			}
			return
		}
		time.Sleep(50 * time.Millisecond)
	}
	t.Fatal("超时检测没生效")
}

func TestCancelQueued(t *testing.T) {
	st := NewStore()
	j := &Job{Name: "x", Argv: []string{"echo"}}
	id, _ := st.Submit(j)
	if !st.Cancel(id) {
		t.Fatal("排队中的任务应可取消")
	}
	got, _ := st.Get(id)
	if got.Status != StatusCancelled {
		t.Fatalf("状态应为 cancelled，实际 %s", got.Status)
	}
}

func TestStateRoundTrip(t *testing.T) {
	dir := t.TempDir()
	path := dir + "/state.json"

	st := NewStore(path)
	if _, err := st.Load(); err != nil {
		t.Fatalf("首次 Load 不应报错：%v", err)
	}
	id, _ := st.Submit(&Job{Name: "e2e", Argv: []string{"echo", "hi"},
		TimeoutSec: 30, IdemKey: "k-roundtrip"})
	st.MarkRunning(id, func() {})
	st.Finish(id, StatusSucceeded, 0, "hi", "", "")

	st2 := NewStore(path)
	if _, err := st2.Load(); err != nil {
		t.Fatalf("第二次 Load 报错：%v", err)
	}
	got, ok := st2.Get(id)
	if !ok {
		t.Fatal("恢复后应能找到任务")
	}
	if got.Status != StatusSucceeded || got.Stdout != "hi" {
		t.Fatalf("字段没恢复对：status=%s stdout=%q", got.Status, got.Stdout)
	}
	if got.IdemKey != "k-roundtrip" {
		t.Fatalf("幂等 key 没恢复：%q", got.IdemKey)
	}
}

func TestStateRecoverRunningMarkedFailed(t *testing.T) {
	dir := t.TempDir()
	path := dir + "/state.json"

	st := NewStore(path)
	id, _ := st.Submit(&Job{Name: "half", Argv: []string{"echo"}})
	st.MarkRunning(id, func() {}) // 模拟「跑到一半进程被杀」

	st2 := NewStore(path)
	queued, err := st2.Load()
	if err != nil {
		t.Fatalf("Load 报错：%v", err)
	}
	if len(queued) != 0 {
		t.Fatalf("运行中的任务不应重新入队：%v", queued)
	}
	got, _ := st2.Get(id)
	if got.Status != StatusFailed {
		t.Fatalf("重启后运行中的任务应标 failed，实际 %s", got.Status)
	}
	if !strings.Contains(got.Error, "重启") {
		t.Fatalf("错误信息应说明重启中断：%q", got.Error)
	}
}

func TestStateQueuedReenqueue(t *testing.T) {
	dir := t.TempDir()
	path := dir + "/state.json"

	st := NewStore(path)
	id, _ := st.Submit(&Job{Name: "waiting", Argv: []string{"echo"}})
	// 没有 worker 消费：任务保持 queued
	if got, _ := st.Get(id); got.Status != StatusQueued {
		t.Fatalf("应为 queued，实际 %s", got.Status)
	}

	st2 := NewStore(path)
	queued, err := st2.Load()
	if err != nil {
		t.Fatalf("Load 报错：%v", err)
	}
	if len(queued) != 1 || queued[0] != id {
		t.Fatalf("排队任务应被返回用于重新入队：%v", queued)
	}
}

func TestNoStateFileWhenDisabled(t *testing.T) {
	st := NewStore("") // 不持久化
	id, _ := st.Submit(&Job{Name: "x", Argv: []string{"echo"}})
	if _, ok := st.Get(id); !ok {
		t.Fatal("无持久化时任务也应能查")
	}
}
