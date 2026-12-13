// 轻量向量库：IVF-Flat（k-means 聚类 + 倒排表）—— 给「角色/场景/台词检索」用的本地检索层。
//
// 为什么自己写而不是上 Milvus/Qdrant：
//   数据量几万条、单机、要能随管线一起打包 —— 引一个服务端数据库只为了 top-k 不划算。
//   这里 300 行把「向量归一化 + k-means + 倒排检索 + 落盘」做掉，C++ 侧管计算和 IO，
//   Python 侧只负责把 numpy 数组喂进来、把 id/分数拿回去。
//
// 约定（与 core/vectordb.py 一致）：
//   向量文件 .f32  magic "FVEC" + dim(u32) + n(u64) + n*dim 个 float32（行主序）
//   索引文件 .vdb  magic "MJDV" + version + dim + n + k + centroids + offsets + ids + vecs
//   检索按余弦相似度：写入前统一归一化，检索就是点积
//
// 命令：
//   vdb build  --vectors in.f32 --index out.vdb [--k 64] [--iters 8]
//   vdb search --index in.vdb --query q.f32 [--topk 10] [--nprobe 8]
//   vdb stats  --index in.vdb
//
// 输出：每行一个 JSON {"id":N,"score":0.123}

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <numeric>
#include <random>
#include <set>
#include <string>
#include <vector>

namespace {

constexpr uint32_t MAGIC_VEC = 0x43455646;  // "FVEC"
constexpr uint32_t MAGIC_IDX = 0x56444A4D;  // "MJDV"
constexpr uint32_t VERSION = 1;

struct VecSet {
    uint32_t dim = 0;
    uint64_t n = 0;
    std::vector<float> data;  // n*dim，已归一化

    const float* row(uint64_t i) const { return data.data() + i * dim; }
};

struct Index {
    uint32_t dim = 0;
    uint64_t n = 0;
    uint32_t k = 0;       // 聚类数
    uint32_t nprobe = 8;  // 默认探测的倒排表数
    std::vector<float> centroids;      // k*dim
    std::vector<uint64_t> offsets;     // k+1
    std::vector<uint32_t> ids;         // n
    std::vector<float> vectors;        // n*dim

    const float* vec(uint64_t i) const { return vectors.data() + i * dim; }
};

inline float dot(const float* a, const float* b, uint32_t d) {
    // -O2 下编译器自动向量化；fma 用不上也不影响（内存带宽是上限）
    float s = 0.f;
    for (uint32_t i = 0; i < d; ++i) s += a[i] * b[i];
    return s;
}

inline void normalize(float* v, uint32_t d) {
    float n2 = 0.f;
    for (uint32_t i = 0; i < d; ++i) n2 += v[i] * v[i];
    if (n2 <= 0.f) return;
    float inv = 1.f / std::sqrt(n2);
    for (uint32_t i = 0; i < d; ++i) v[i] *= inv;
}

bool read_vec_file(const std::string& path, VecSet& out) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    uint32_t magic = 0, dim = 0;
    uint64_t n = 0;
    f.read(reinterpret_cast<char*>(&magic), 4);
    f.read(reinterpret_cast<char*>(&dim), 4);
    f.read(reinterpret_cast<char*>(&n), 8);
    if (!f || magic != MAGIC_VEC || dim == 0 || n == 0) return false;
    out.dim = dim;
    out.n = n;
    out.data.resize(static_cast<size_t>(n) * dim);
    f.read(reinterpret_cast<char*>(out.data.data()), static_cast<std::streamsize>(out.data.size() * 4));
    if (!f) return false;
    for (uint64_t i = 0; i < n; ++i) normalize(&out.data[i * dim], dim);
    return true;
}

bool write_index(const std::string& path, const Index& idx) {
    std::ofstream f(path, std::ios::binary);
    if (!f) return false;
    f.write(reinterpret_cast<const char*>(&MAGIC_IDX), 4);
    f.write(reinterpret_cast<const char*>(&VERSION), 4);
    f.write(reinterpret_cast<const char*>(&idx.dim), 4);
    f.write(reinterpret_cast<const char*>(&idx.n), 8);
    f.write(reinterpret_cast<const char*>(&idx.k), 4);
    f.write(reinterpret_cast<const char*>(&idx.nprobe), 4);
    f.write(reinterpret_cast<const char*>(idx.centroids.data()),
            static_cast<std::streamsize>(idx.centroids.size() * 4));
    f.write(reinterpret_cast<const char*>(idx.offsets.data()),
            static_cast<std::streamsize>(idx.offsets.size() * 8));
    f.write(reinterpret_cast<const char*>(idx.ids.data()),
            static_cast<std::streamsize>(idx.ids.size() * 4));
    f.write(reinterpret_cast<const char*>(idx.vectors.data()),
            static_cast<std::streamsize>(idx.vectors.size() * 4));
    return static_cast<bool>(f);
}

bool read_index(const std::string& path, Index& idx) {
    std::ifstream f(path, std::ios::binary);
    if (!f) return false;
    uint32_t magic = 0, version = 0;
    f.read(reinterpret_cast<char*>(&magic), 4);
    f.read(reinterpret_cast<char*>(&version), 4);
    if (!f || magic != MAGIC_IDX || version != VERSION) return false;
    f.read(reinterpret_cast<char*>(&idx.dim), 4);
    f.read(reinterpret_cast<char*>(&idx.n), 8);
    f.read(reinterpret_cast<char*>(&idx.k), 4);
    f.read(reinterpret_cast<char*>(&idx.nprobe), 4);
    idx.centroids.resize(static_cast<size_t>(idx.k) * idx.dim);
    idx.offsets.resize(idx.k + 1);
    idx.ids.resize(idx.n);
    idx.vectors.resize(static_cast<size_t>(idx.n) * idx.dim);
    f.read(reinterpret_cast<char*>(idx.centroids.data()),
           static_cast<std::streamsize>(idx.centroids.size() * 4));
    f.read(reinterpret_cast<char*>(idx.offsets.data()),
           static_cast<std::streamsize>(idx.offsets.size() * 8));
    f.read(reinterpret_cast<char*>(idx.ids.data()),
           static_cast<std::streamsize>(idx.ids.size() * 4));
    f.read(reinterpret_cast<char*>(idx.vectors.data()),
           static_cast<std::streamsize>(idx.vectors.size() * 4));
    return static_cast<bool>(f);
}

// k-means：小样本 + 少量迭代就够（聚类只决定候选桶，精度靠 nprobe 兜）
void kmeans(const VecSet& v, uint32_t k, int iters, std::vector<float>& centroids) {
    std::mt19937 rng(42);
    uint32_t d = v.dim;
    // 样本数上限 10000：k-means 的代价是 O(样本×k×d)，全量不划算
    uint64_t sample_n = std::min<uint64_t>(v.n, 10000);
    std::vector<uint32_t> sample(sample_n);
    std::iota(sample.begin(), sample.end(), 0);
    std::shuffle(sample.begin(), sample.end(), rng);
    sample.resize(sample_n);

    centroids.assign(static_cast<size_t>(k) * d, 0.f);
    for (uint32_t c = 0; c < k; ++c) {
        uint32_t src = sample[static_cast<size_t>(c) * sample_n / k];
        std::memcpy(&centroids[static_cast<size_t>(c) * d], v.row(src), d * sizeof(float));
    }

    std::vector<uint32_t> assign(sample_n, 0);
    std::vector<double> sums(static_cast<size_t>(k) * d, 0.0);
    std::vector<uint32_t> counts(k, 0);
    for (int it = 0; it < iters; ++it) {
        std::fill(sums.begin(), sums.end(), 0.0);
        std::fill(counts.begin(), counts.end(), 0);
        for (uint64_t s = 0; s < sample_n; ++s) {
            const float* x = v.row(sample[s]);
            uint32_t best = 0;
            float best_sim = -std::numeric_limits<float>::infinity();
            for (uint32_t c = 0; c < k; ++c) {
                float sim = dot(x, &centroids[static_cast<size_t>(c) * d], d);
                if (sim > best_sim) { best_sim = sim; best = c; }
            }
            assign[s] = best;
            counts[best]++;
            double* acc = &sums[static_cast<size_t>(best) * d];
            for (uint32_t i = 0; i < d; ++i) acc[i] += x[i];
        }
        for (uint32_t c = 0; c < k; ++c) {
            if (counts[c] == 0) continue;  // 空簇保持原质心，避免 NaN
            float* cen = &centroids[static_cast<size_t>(c) * d];
            for (uint32_t i = 0; i < d; ++i) {
                cen[i] = static_cast<float>(sums[static_cast<size_t>(c) * d + i] / counts[c]);
            }
            normalize(cen, d);
        }
    }
}

uint32_t assign_one(const float* x, const std::vector<float>& centroids, uint32_t k, uint32_t d) {
    uint32_t best = 0;
    float best_sim = -std::numeric_limits<float>::infinity();
    for (uint32_t c = 0; c < k; ++c) {
        float sim = dot(x, &centroids[static_cast<size_t>(c) * d], d);
        if (sim > best_sim) { best_sim = sim; best = c; }
    }
    return best;
}

bool cmd_build(const std::string& vec_path, const std::string& idx_path,
               uint32_t k, int iters, const std::string& ids_path = "") {
    VecSet vs;
    if (!read_vec_file(vec_path, vs)) {
        std::cerr << "cannot read vectors: " << vec_path << "\n";
        return false;
    }
    Index idx;
    idx.dim = vs.dim;
    idx.n = vs.n;
    idx.k = std::max<uint32_t>(1, std::min<uint32_t>(k, static_cast<uint32_t>(vs.n)));

    kmeans(vs, idx.k, iters, idx.centroids);

    // 分配到倒排表（用 count → prefix sum → 填充，避免 vector<vector> 的碎片）
    std::vector<uint32_t> bucket(vs.n);
    std::vector<uint64_t> counts(idx.k + 1, 0);
    for (uint64_t i = 0; i < vs.n; ++i) {
        bucket[i] = assign_one(vs.row(i), idx.centroids, idx.k, idx.dim);
        counts[bucket[i] + 1]++;
    }
    idx.offsets.assign(idx.k + 1, 0);
    for (uint32_t c = 0; c < idx.k; ++c) idx.offsets[c + 1] = idx.offsets[c] + counts[c + 1];

    // 外部 id 表：Python 侧的记忆 id / 素材 id 要原样带回，不能只用 0..n-1
    std::vector<uint32_t> ext_ids;
    if (!ids_path.empty()) {
        std::ifstream idf(ids_path);
        if (!idf) {
            std::cerr << "cannot read ids: " << ids_path << "\n";
            return false;
        }
        uint64_t v = 0;
        while (idf >> v) ext_ids.push_back(static_cast<uint32_t>(v));
        if (ext_ids.size() != vs.n) {
            std::cerr << "ids count mismatch: " << ext_ids.size() << " vs " << vs.n << "\n";
            return false;
        }
    }

    idx.ids.resize(vs.n);
    idx.vectors.resize(vs.data.size());
    std::vector<uint64_t> cursor = idx.offsets;
    for (uint64_t i = 0; i < vs.n; ++i) {
        uint32_t b = bucket[i];
        uint64_t pos = cursor[b]++;
        idx.ids[pos] = ext_ids.empty() ? static_cast<uint32_t>(i) : ext_ids[i];
        std::memcpy(&idx.vectors[static_cast<size_t>(pos) * idx.dim], vs.row(i),
                    idx.dim * sizeof(float));
    }
    if (!write_index(idx_path, idx)) {
        std::cerr << "cannot write index: " << idx_path << "\n";
        return false;
    }
    std::cout << "built: n=" << idx.n << " dim=" << idx.dim << " k=" << idx.k
              << " file=" << idx_path << "\n";
    return true;
}

bool cmd_search(const std::string& idx_path, const std::string& query_path,
                uint32_t topk, uint32_t nprobe) {
    auto t_load0 = std::chrono::steady_clock::now();
    Index idx;
    if (!read_index(idx_path, idx)) {
        std::cerr << "cannot read index: " << idx_path << "\n";
        return false;
    }
    VecSet q;
    if (!read_vec_file(query_path, q) || q.dim != idx.dim) {
        std::cerr << "query dim mismatch or unreadable\n";
        return false;
    }
    auto t_scan0 = std::chrono::steady_clock::now();
    uint32_t probe = std::max<uint32_t>(1, std::min<uint32_t>(nprobe, idx.k));
    // 一次进程处理文件里的所有查询行：进程启动 + 索引加载只做一次，
    // 否则单条查询的耗时会被「读 25MB 索引」淹没（实测 40ms vs 1ms）。
    for (uint64_t qi = 0; qi < q.n; ++qi) {
        const float* qv = q.row(qi);
        std::vector<uint32_t> order(idx.k);
        std::iota(order.begin(), order.end(), 0);
        std::vector<float> csim(idx.k);
        for (uint32_t c = 0; c < idx.k; ++c) {
            csim[c] = dot(qv, &idx.centroids[static_cast<size_t>(c) * idx.dim], idx.dim);
        }
        std::partial_sort(order.begin(), order.begin() + probe, order.end(),
                          [&](uint32_t a, uint32_t b) { return csim[a] > csim[b]; });

        std::vector<std::pair<float, uint32_t>> hits;
        hits.reserve(static_cast<size_t>(topk) * 4);
        for (uint32_t j = 0; j < probe; ++j) {
            uint32_t c = order[j];
            for (uint64_t p = idx.offsets[c]; p < idx.offsets[c + 1]; ++p) {
                float s = dot(qv, &idx.vectors[static_cast<size_t>(p) * idx.dim], idx.dim);
                hits.emplace_back(s, idx.ids[p]);
            }
        }
        uint32_t kk = std::min<uint32_t>(topk, static_cast<uint32_t>(hits.size()));
        std::partial_sort(hits.begin(), hits.begin() + kk, hits.end(),
                          [](const auto& a, const auto& b) { return a.first > b.first; });
        for (uint32_t i = 0; i < kk; ++i) {
            std::printf("{\"q\":%llu,\"id\":%u,\"score\":%.6f}\n",
                        static_cast<unsigned long long>(qi), hits[i].second, hits[i].first);
        }
    }
    auto t_end = std::chrono::steady_clock::now();
    double load_ms = std::chrono::duration<double, std::milli>(t_scan0 - t_load0).count();
    double scan_ms = std::chrono::duration<double, std::milli>(t_end - t_scan0).count();
    // 计时走 stderr，stdout 只留检索结果（调用方按行解析）
    std::fprintf(stderr, "{\"load_ms\":%.3f,\"scan_ms\":%.3f,\"queries\":%llu}\n",
                 load_ms, scan_ms, static_cast<unsigned long long>(q.n));
    return true;
}

void cmd_stats(const std::string& idx_path) {
    Index idx;
    if (!read_index(idx_path, idx)) {
        std::cerr << "cannot read index: " << idx_path << "\n";
        return;
    }
    std::printf("{\"n\":%llu,\"dim\":%u,\"k\":%u,\"nprobe\":%u}\n",
                static_cast<unsigned long long>(idx.n), idx.dim, idx.k, idx.nprobe);
}



struct EntryRef {
    uint32_t bucket;
    uint32_t id;
    const float* vec;
};

// 按桶重新排布后写文件：用计数排序，O(n) 而不是 sort 的 O(n log n)。
bool write_reorganized(const std::string& out_path, const Index& idx,
                       const std::vector<uint32_t>& bucket,
                       const std::vector<uint32_t>& ids,
                       const std::vector<float>& vectors) {
    Index out = idx;
    out.n = ids.size();
    std::vector<uint64_t> counts(idx.k + 1, 0);
    for (uint32_t b : bucket) counts[b + 1]++;
    out.offsets.assign(idx.k + 1, 0);
    for (uint32_t c = 0; c < idx.k; ++c) out.offsets[c + 1] = out.offsets[c] + counts[c + 1];

    out.ids.assign(out.n, 0);
    out.vectors.assign(static_cast<size_t>(out.n) * idx.dim, 0.f);
    std::vector<uint64_t> cursor = out.offsets;
    for (size_t i = 0; i < ids.size(); ++i) {
        uint64_t pos = cursor[bucket[i]]++;
        out.ids[pos] = ids[i];
        std::memcpy(&out.vectors[pos * idx.dim], &vectors[i * idx.dim],
                    idx.dim * sizeof(float));
    }

    std::string tmp = out_path + ".tmp";
    if (!write_index(tmp, out)) {
        std::cerr << "cannot write: " << tmp << "\n";
        return false;
    }
    std::remove(out_path.c_str());
    if (std::rename(tmp.c_str(), out_path.c_str()) != 0) {
        std::cerr << "cannot rename to: " << out_path << "\n";
        return false;
    }
    // 只输出数字：路径里的反斜杠会让 JSON 非法（调用方只需要 n/k）
    std::printf("{\"n\":%llu,\"k\":%u}\n",
                static_cast<unsigned long long>(out.n), out.k);
    return true;
}

// cmd_add：在已有索引上追加向量（复用质心，不重训 k-means）。
bool cmd_add(const std::string& idx_path, const std::string& vec_path,
             const std::string& ids_csv, const std::string& out_path) {
    Index idx;
    if (!read_index(idx_path, idx)) {
        std::cerr << "cannot read index: " << idx_path << "\n";
        return false;
    }
    VecSet add;
    if (!read_vec_file(vec_path, add) || add.dim != idx.dim) {
        std::cerr << "vectors dim mismatch or unreadable\n";
        return false;
    }

    std::vector<uint32_t> bucket;
    std::vector<uint32_t> ids;
    std::vector<float> vectors;
    bucket.reserve(idx.n + add.n);
    ids.reserve(idx.n + add.n);
    vectors.reserve((idx.n + add.n) * idx.dim);
    for (uint32_t c = 0; c < idx.k; ++c) {
        for (uint64_t p = idx.offsets[c]; p < idx.offsets[c + 1]; ++p) {
            bucket.push_back(c);
            ids.push_back(idx.ids[p]);
            vectors.insert(vectors.end(),
                           idx.vectors.begin() + p * idx.dim,
                           idx.vectors.begin() + (p + 1) * idx.dim);
        }
    }

    // 新 id：默认从「现有最大 id + 1」开始，也可以用 --ids 显式指定
    uint32_t next_id = 0;
    for (uint32_t v : idx.ids) next_id = std::max(next_id, v + 1);
    std::vector<uint32_t> explicit_ids;
    if (!ids_csv.empty()) {
        size_t start = 0;
        while (start < ids_csv.size()) {
            size_t comma = ids_csv.find(',', start);
            std::string tok = ids_csv.substr(start, comma == std::string::npos ? std::string::npos
                                                                              : comma - start);
            if (!tok.empty()) explicit_ids.push_back(static_cast<uint32_t>(std::stoul(tok)));
            if (comma == std::string::npos) break;
            start = comma + 1;
        }
        if (explicit_ids.size() != add.n) {
            std::cerr << "--ids 数量与向量数不一致\n";
            return false;
        }
    }

    for (uint64_t i = 0; i < add.n; ++i) {
        const float* v = add.row(i);
        uint32_t b = assign_one(v, idx.centroids, idx.k, idx.dim);
        bucket.push_back(b);
        ids.push_back(explicit_ids.empty() ? next_id++ : explicit_ids[i]);
        vectors.insert(vectors.end(), v, v + idx.dim);
    }
    return write_reorganized(out_path, idx, bucket, ids, vectors);
}

// cmd_del：按 id 删除向量（过滤后重写；空桶查询时自然跳过）。
bool cmd_del(const std::string& idx_path, const std::string& ids_csv,
             const std::string& out_path) {
    Index idx;
    if (!read_index(idx_path, idx)) {
        std::cerr << "cannot read index: " << idx_path << "\n";
        return false;
    }
    std::set<uint32_t> drop;
    size_t start = 0;
    while (start < ids_csv.size()) {
        size_t comma = ids_csv.find(',', start);
        std::string tok = ids_csv.substr(start, comma == std::string::npos ? std::string::npos
                                                                          : comma - start);
        if (!tok.empty()) drop.insert(static_cast<uint32_t>(std::stoul(tok)));
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    if (drop.empty()) {
        std::cerr << "--ids 为空\n";
        return false;
    }

    std::vector<uint32_t> bucket, ids;
    std::vector<float> vectors;
    for (uint32_t c = 0; c < idx.k; ++c) {
        for (uint64_t p = idx.offsets[c]; p < idx.offsets[c + 1]; ++p) {
            if (drop.count(idx.ids[p])) continue;
            bucket.push_back(c);
            ids.push_back(idx.ids[p]);
            vectors.insert(vectors.end(),
                           idx.vectors.begin() + p * idx.dim,
                           idx.vectors.begin() + (p + 1) * idx.dim);
        }
    }
    return write_reorganized(out_path, idx, bucket, ids, vectors);
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) {
        std::cerr << "usage: vdb build|search|stats|add|del ...\n";
        return 2;
    }
    std::string cmd = argv[1];
    std::string vec, index, query, ids, out;
    uint32_t k = 64, topk = 10, nprobe = 8;
    int iters = 8;
    for (int i = 2; i < argc; ++i) {
        std::string a = argv[i];
        auto next = [&](std::string& dst) {
            if (i + 1 < argc) dst = argv[++i];
        };
        if (a == "--vectors") next(vec);
        else if (a == "--index") next(index);
        else if (a == "--query") next(query);
        else if (a == "--ids") next(ids);
        else if (a == "--out") next(out);
        else if (a == "--k") { if (i + 1 < argc) k = static_cast<uint32_t>(std::atoi(argv[++i])); }
        else if (a == "--topk") { if (i + 1 < argc) topk = static_cast<uint32_t>(std::atoi(argv[++i])); }
        else if (a == "--nprobe") { if (i + 1 < argc) nprobe = static_cast<uint32_t>(std::atoi(argv[++i])); }
        else if (a == "--iters") { if (i + 1 < argc) iters = std::atoi(argv[++i]); }
    }
    if (cmd == "build") return cmd_build(vec, index, k, iters, ids) ? 0 : 1;
    if (cmd == "search") return cmd_search(index, query, topk, nprobe) ? 0 : 1;
    if (cmd == "stats") { cmd_stats(index); return 0; }
    if (cmd == "add") {
        return cmd_add(index, vec, ids, out.empty() ? index : out) ? 0 : 1;
    }
    if (cmd == "del") {
        return cmd_del(index, ids, out.empty() ? index : out) ? 0 : 1;
    }
    std::cerr << "unknown command: " << cmd << "\n";
    return 2;
}
