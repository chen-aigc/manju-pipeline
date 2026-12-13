package main

import (
	"encoding/binary"
	"errors"
	"math"
	"os"
	"sort"
	"sync"
)

// 向量库检索（Go 侧）：把 Python/C++ 建好的 .vdb 索引加载进内存，常驻服务。
//
// 为什么检索放在 Go：
//   索引加载是「一次性成本」，但 Python 每次查都要起子进程 + 读整个索引
//   （10 万条 25MB，单条查询 40ms 里 15ms 是加载）。Go 服务启动时加载一次，
//   之后每次查询只在内存里扫 nprobe 个倒排表 —— 延迟从毫秒级降到亚毫秒级。
//
// 为什么入库放在 Python：
//   入库要做 embedding（调模型 / 读本地向量）、归一化、拼 ids，
//   这些是 Python 生态的强项；建完索引后让 Go reload 一次即可。
//
// 文件格式（与 native/vectordb/vdb.cpp 一致，小端）：
//   magic "MJDV"(4) + version(4) + dim(4) + n(8) + k(4) + nprobe(4)
//   + centroids(k*dim f32) + offsets((k+1) u64) + ids(n u32) + vectors(n*dim f32)

const (
	vdbMagic   = 0x56444A4D // "MJDV"
	vdbVersion = 1
)

type VDB struct {
	mu        sync.RWMutex
	dim       uint32
	n         uint64
	k         uint32
	centroids []float32
	offsets   []uint64
	ids       []uint32
	vectors   []float32
	path      string
}

// dotF32 余弦相似度的核心（向量已归一化）：-O2 下编译器自动向量化。
func dotF32(a, b []float32) float32 {
	var s float32
	for i := range a {
		s += a[i] * b[i]
	}
	return s
}

// LoadVDB 读索引文件；格式不对返回错误（启动时就暴露，别等到查询）。
func LoadVDB(path string) (*VDB, error) {
	raw, err := os.ReadFile(path)
	if err != nil {
		return nil, err
	}
	if len(raw) < 28 {
		return nil, errors.New("vdb 文件太短")
	}
	if binary.LittleEndian.Uint32(raw[0:4]) != vdbMagic {
		return nil, errors.New("vdb magic 不匹配")
	}
	if binary.LittleEndian.Uint32(raw[4:8]) != vdbVersion {
		return nil, errors.New("vdb 版本不支持")
	}
	v := &VDB{path: path}
	v.dim = binary.LittleEndian.Uint32(raw[8:12])
	v.n = binary.LittleEndian.Uint64(raw[12:20])
	v.k = binary.LittleEndian.Uint32(raw[20:24])
	_ = binary.LittleEndian.Uint32(raw[24:28]) // 默认 nprobe 由查询参数覆盖

	off := 28
	needCent := int(v.k) * int(v.dim) * 4
	needOff := (int(v.k) + 1) * 8
	needIds := int(v.n) * 4
	needVec := int(v.n) * int(v.dim) * 4
	if len(raw) < off+needCent+needOff+needIds+needVec {
		return nil, errors.New("vdb 文件长度与头部不符")
	}
	v.centroids = make([]float32, int(v.k)*int(v.dim))
	for i := range v.centroids {
		v.centroids[i] = math.Float32frombits(binary.LittleEndian.Uint32(raw[off+i*4 : off+i*4+4]))
	}
	off += needCent
	v.offsets = make([]uint64, int(v.k)+1)
	for i := range v.offsets {
		v.offsets[i] = binary.LittleEndian.Uint64(raw[off+i*8 : off+i*8+8])
	}
	off += needOff
	v.ids = make([]uint32, v.n)
	for i := range v.ids {
		v.ids[i] = binary.LittleEndian.Uint32(raw[off+i*4 : off+i*4+4])
	}
	off += needIds
	v.vectors = make([]float32, int(v.n)*int(v.dim))
	for i := range v.vectors {
		v.vectors[i] = math.Float32frombits(binary.LittleEndian.Uint32(raw[off+i*4 : off+i*4+4]))
	}
	return v, nil
}

// Reload 换索引：Python 入库重建后调用，避免重启服务。
func (v *VDB) Reload(path string) error {
	nv, err := LoadVDB(path)
	if err != nil {
		return err
	}
	v.mu.Lock()
	v.dim, v.n, v.k = nv.dim, nv.n, nv.k
	v.centroids, v.offsets, v.ids, v.vectors = nv.centroids, nv.offsets, nv.ids, nv.vectors
	v.path = path
	v.mu.Unlock()
	return nil
}

// Stats 给 /vdb/stats 用。
func (v *VDB) Stats() map[string]any {
	v.mu.RLock()
	defer v.mu.RUnlock()
	return map[string]any{
		"dim": v.dim, "n": v.n, "k": v.k, "path": v.path,
		"centroids_bytes": len(v.centroids) * 4, "vectors_bytes": len(v.vectors) * 4,
	}
}

type Hit struct {
	ID    uint32  `json:"id"`
	Score float32 `json:"score"`
}

// Search 检索 top-k：先找最近 nprobe 个质心，只扫这些倒排表。
func (v *VDB) Search(query []float32, topk, nprobe int) ([]Hit, error) {
	v.mu.RLock()
	defer v.mu.RUnlock()
	if int(v.dim) != len(query) {
		return nil, errors.New("query 维度与索引不一致")
	}
	if topk <= 0 {
		topk = 10
	}
	probe := nprobe
	if probe <= 0 || uint32(probe) > v.k {
		probe = int(v.k)
	}
	// 质心相似度：k 一般几百，直接全算再取前 probe
	type cand struct {
		c   int
		sim float32
	}
	cs := make([]cand, v.k)
	for c := 0; c < int(v.k); c++ {
		cs[c] = cand{c: c, sim: dotF32(query, v.centroids[c*int(v.dim):(c+1)*int(v.dim)])}
	}
	sort.Slice(cs, func(a, b int) bool { return cs[a].sim > cs[b].sim })

	hits := make([]Hit, 0, topk*4)
	for j := 0; j < probe; j++ {
		c := cs[j].c
		for p := v.offsets[c]; p < v.offsets[c+1]; p++ {
			s := dotF32(query, v.vectors[int(p)*int(v.dim):(int(p)+1)*int(v.dim)])
			hits = append(hits, Hit{ID: v.ids[p], Score: s})
		}
	}
	sort.Slice(hits, func(a, b int) bool { return hits[a].Score > hits[b].Score })
	if len(hits) > topk {
		hits = hits[:topk]
	}
	return hits, nil
}
