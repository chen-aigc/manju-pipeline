package main

import (
	"encoding/binary"
	"math"
	"os"
	"path/filepath"
	"testing"
)

// writeFakeVDB 按 vdb.cpp 的格式造一个小索引：
// 2 个簇、4 条向量，方便验证「加载 + 检索」这条链路。
func writeFakeVDB(t *testing.T, path string) {
	t.Helper()
	dim := uint32(2)
	k := uint32(2)
	centroids := []float32{1, 0, 0, 1}
	offsets := []uint64{0, 2, 4}
	ids := []uint32{10, 11, 12, 13}
	vectors := []float32{1, 0, 0.9, 0.1, 0, 1, 0.1, 0.9}
	n := uint64(4)

	buf := make([]byte, 0, 28+len(centroids)*4+len(offsets)*8+len(ids)*4+len(vectors)*4)
	putU32 := func(v uint32) { b := make([]byte, 4); binary.LittleEndian.PutUint32(b, v); buf = append(buf, b...) }
	putU64 := func(v uint64) { b := make([]byte, 8); binary.LittleEndian.PutUint64(b, v); buf = append(buf, b...) }
	putU32(vdbMagic)
	putU32(vdbVersion)
	putU32(dim)
	putU64(n)
	putU32(k)
	putU32(8)
	for _, f := range centroids {
		putU32(math.Float32bits(f))
	}
	for _, o := range offsets {
		putU64(o)
	}
	for _, id := range ids {
		putU32(id)
	}
	for _, f := range vectors {
		putU32(math.Float32bits(f))
	}
	if err := os.WriteFile(path, buf, 0o644); err != nil {
		t.Fatal(err)
	}
}

func TestVDBLoadAndSearch(t *testing.T) {
	path := filepath.Join(t.TempDir(), "t.vdb")
	writeFakeVDB(t, path)

	v, err := LoadVDB(path)
	if err != nil {
		t.Fatalf("LoadVDB: %v", err)
	}
	if v.n != 4 || v.dim != 2 || v.k != 2 {
		t.Fatalf("头部解析错误: n=%d dim=%d k=%d", v.n, v.dim, v.k)
	}

	hits, err := v.Search([]float32{1, 0}, 2, 2) // 全探测 = 精确
	if err != nil {
		t.Fatal(err)
	}
	if len(hits) != 2 {
		t.Fatalf("应返回 2 条，实际 %d", len(hits))
	}
	if hits[0].ID != 10 {
		t.Fatalf("最相似应是 id=10，实际 %d", hits[0].ID)
	}
	if hits[0].Score <= hits[1].Score {
		t.Fatalf("结果应按分数降序：%v", hits)
	}
}

func TestVDBSearchDimMismatch(t *testing.T) {
	path := filepath.Join(t.TempDir(), "t.vdb")
	writeFakeVDB(t, path)
	v, _ := LoadVDB(path)
	if _, err := v.Search([]float32{1, 0, 0}, 2, 2); err == nil {
		t.Fatal("维度不匹配应报错")
	}
}

func TestVDBReload(t *testing.T) {
	dir := t.TempDir()
	p1 := filepath.Join(dir, "a.vdb")
	p2 := filepath.Join(dir, "b.vdb")
	writeFakeVDB(t, p1)
	writeFakeVDB(t, p2)
	v, _ := LoadVDB(p1)
	if err := v.Reload(p2); err != nil {
		t.Fatal(err)
	}
	if v.path != p2 {
		t.Fatalf("reload 后路径应为 %s，实际 %s", p2, v.path)
	}
	if v.Stats()["n"] != uint64(4) {
		t.Fatalf("reload 后 n 应保持 4")
	}
}

func TestVDBStats(t *testing.T) {
	path := filepath.Join(t.TempDir(), "t.vdb")
	writeFakeVDB(t, path)
	v, _ := LoadVDB(path)
	st := v.Stats()
	if st["dim"] != uint32(2) {
		t.Fatalf("stats.dim 应为 2，实际 %v", st["dim"])
	}
}
