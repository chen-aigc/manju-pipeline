// 多线程文件内容指纹（XXH64）—— 用于素材去重 / 重复出图检测。
//
// 为什么用 C++ 写这个：
//   管线里「找出重复素材」要扫几千个文件、几百 MB，Python 的 hashlib 虽然是 C 实现，
//   但遍历 + 打开 + 分块读取都在 Python 层，几千个文件就是几千次 Python 调用；
//   这里用一个进程 + 线程池 + 自己实现的 XXH64，把读取和计算都压在 C++ 侧。
//
// 输出：JSON Lines，每行 {"path": "...", "size": N, "hash": "十六进制"}
// 调用：fingerprint.exe --root <目录> [--jobs 8] [--out out.jsonl]
//      指纹要稳定：同内容必然同 hash（用于跨次运行比对）。

#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

namespace fs = std::filesystem;

// ---------------- XXH64（自实现，避免引入第三方依赖） ----------------
static constexpr uint64_t PRIME1 = 11400714785074694791ULL;
static constexpr uint64_t PRIME2 = 14029467366897019727ULL;
static constexpr uint64_t PRIME3 = 1609587929392839161ULL;
static constexpr uint64_t PRIME4 = 9650029242287828579ULL;
static constexpr uint64_t PRIME5 = 2870177450012600261ULL;

static inline uint64_t rotl64(uint64_t x, int r) { return (x << r) | (x >> (64 - r)); }
static inline uint64_t read64(const uint8_t* p) {
    uint64_t v;
    std::memcpy(&v, p, 8);  // 小端机器（x86/ARM64 Windows）直接读
    return v;
}
static inline uint32_t read32(const uint8_t* p) {
    uint32_t v;
    std::memcpy(&v, p, 4);
    return v;
}
static inline uint64_t round64(uint64_t acc, uint64_t input) {
    acc += input * PRIME2;
    acc = rotl64(acc, 31);
    acc *= PRIME1;
    return acc;
}
static inline uint64_t merge64(uint64_t acc, uint64_t val) {
    val = round64(0, val);
    acc ^= val;
    acc = acc * PRIME1 + PRIME4;
    return acc;
}

struct Xxh64 {
    uint64_t seed;
    uint64_t total;
    uint64_t v1, v2, v3, v4;

    explicit Xxh64(uint64_t s = 0) : seed(s), total(0) {
        v1 = s + PRIME1 + PRIME2;
        v2 = s + PRIME2;
        v3 = s;
        v4 = s - PRIME1;
    }

    void update(const uint8_t* data, size_t len) {
        total += len;
        // 先把上次残留补齐成一个 32 字节块（分块读取时跨块边界的处理）
        if (tail_len_ > 0) {
            size_t take = std::min(size_t(32) - tail_len_, len);
            std::memcpy(tail_ + tail_len_, data, take);
            tail_len_ += take;
            data += take;
            len -= take;
            if (tail_len_ == 32) {
                process_block(tail_);
                tail_len_ = 0;
            }
        }
        while (len >= 32) {
            process_block(data);
            data += 32;
            len -= 32;
        }
        if (len > 0) {
            std::memcpy(tail_, data, len);
            tail_len_ = len;
        }
    }

    uint64_t digest() {
        uint64_t h;
        if (total >= 32) {
            h = rotl64(v1, 1) + rotl64(v2, 7) + rotl64(v3, 12) + rotl64(v4, 18);
            h = merge64(h, v1);
            h = merge64(h, v2);
            h = merge64(h, v3);
            h = merge64(h, v4);
        } else {
            h = seed + PRIME5;
        }
        h += total;

        const uint8_t* p = tail_;
        size_t remaining = tail_len_;
        while (remaining >= 8) {
            uint64_t k = round64(0, read64(p));
            h ^= k;
            h = rotl64(h, 27) * PRIME1 + PRIME4;
            p += 8;
            remaining -= 8;
        }
        if (remaining >= 4) {
            h ^= static_cast<uint64_t>(read32(p)) * PRIME1;
            h = rotl64(h, 23) * PRIME2 + PRIME3;
            p += 4;
            remaining -= 4;
        }
        while (remaining > 0) {
            h ^= (*p) * PRIME5;
            h = rotl64(h, 11) * PRIME1;
            ++p;
            --remaining;
        }
        h ^= h >> 33;
        h *= PRIME2;
        h ^= h >> 29;
        h *= PRIME3;
        h ^= h >> 32;
        return h;
    }

private:
    void process_block(const uint8_t* d) {
        v1 = round64(v1, read64(d));
        v2 = round64(v2, read64(d + 8));
        v3 = round64(v3, read64(d + 16));
        v4 = round64(v4, read64(d + 24));
    }

    uint8_t tail_[32] = {0};
    size_t tail_len_ = 0;
};

// ---------------- 文件扫描 ----------------
static std::string to_hex(uint64_t v) {
    char buf[17];
    std::snprintf(buf, sizeof(buf), "%016llx", static_cast<unsigned long long>(v));
    return std::string(buf);
}

static bool hash_file(const fs::path& p, uint64_t& out_hash, uint64_t& out_size, std::string& err) {
    std::ifstream f(p, std::ios::binary);
    if (!f) {
        err = "cannot open";
        return false;
    }
    Xxh64 hx;
    std::vector<char> buf(1 << 20);  // 1MB 一块：大文件少 syscall，小文件也不浪费
    uint64_t total = 0;
    while (f) {
        f.read(buf.data(), static_cast<std::streamsize>(buf.size()));
        std::streamsize got = f.gcount();
        if (got > 0) {
            hx.update(reinterpret_cast<const uint8_t*>(buf.data()), static_cast<size_t>(got));
            total += static_cast<uint64_t>(got);
        }
    }
    out_hash = hx.digest();
    out_size = total;
    return true;
}

int main(int argc, char** argv) {
    std::string root, out_path;
    int jobs = static_cast<int>(std::thread::hardware_concurrency());
    if (jobs <= 0) jobs = 4;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--root" && i + 1 < argc) root = argv[++i];
        else if (a == "--out" && i + 1 < argc) out_path = argv[++i];
        else if (a == "--jobs" && i + 1 < argc) jobs = std::max(1, std::atoi(argv[++i]));
        else {
            std::cerr << "unknown arg: " << a << "\n";
            return 2;
        }
    }
    if (root.empty()) {
        std::cerr << "usage: fingerprint --root <dir> [--jobs N] [--out file.jsonl]\n";
        return 2;
    }

    std::vector<fs::path> files;
    std::error_code ec;
    for (auto it = fs::recursive_directory_iterator(root, fs::directory_options::skip_permission_denied, ec);
         it != fs::recursive_directory_iterator(); it.increment(ec)) {
        if (ec) { ec.clear(); continue; }
        if (!it->is_regular_file(ec)) continue;
        files.push_back(it->path());
    }
    std::sort(files.begin(), files.end());
    std::cerr << "files: " << files.size() << ", jobs: " << jobs << "\n";

    std::vector<std::string> lines(files.size());
    std::mutex err_mu;
    std::atomic<size_t> next{0};

    auto worker = [&]() {
        while (true) {
            size_t i = next.fetch_add(1);
            if (i >= files.size()) return;
            uint64_t h = 0, sz = 0;
            std::string err;
            if (!hash_file(files[i], h, sz, err)) {
                std::lock_guard<std::mutex> lk(err_mu);
                std::cerr << "[warn] " << files[i].string() << ": " << err << "\n";
                continue;
            }
            std::string path = files[i].string();
            // 路径里的反斜杠/引号做最小转义，保证输出是合法 JSON 行
            std::string esc;
            esc.reserve(path.size() + 8);
            for (char c : path) {
                if (c == '\\' || c == '"') esc += '\\';
                esc += c;
            }
            lines[i] = "{\"path\":\"" + esc + "\",\"size\":" + std::to_string(sz) +
                       ",\"hash\":\"" + to_hex(h) + "\"}";
        }
    };

    std::vector<std::thread> pool;
    for (int i = 0; i < jobs; ++i) pool.emplace_back(worker);
    for (auto& t : pool) t.join();

    std::ostream* os = &std::cout;
    std::ofstream ofs;
    if (!out_path.empty()) {
        ofs.open(out_path, std::ios::binary);
        if (!ofs) {
            std::cerr << "cannot open out: " << out_path << "\n";
            return 2;
        }
        os = &ofs;
    }
    for (auto& l : lines) {
        if (!l.empty()) *os << l << "\n";
    }
    return 0;
}
