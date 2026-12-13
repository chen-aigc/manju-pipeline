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
