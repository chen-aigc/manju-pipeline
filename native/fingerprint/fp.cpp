// 多线程文件内容指纹（XXH64）—— 用于素材去重 / 重复出图检测。
//
// 为什么用 C++ 写这个：
//   管线里「找出重复素材」要扫几千个文件、几百 MB，Python 的 hashlib 虽然是 C 实现，
//   但遍历 + 打开 + 分块读取都在 Python 层，几千个文件就是几千次 Python 调用；
//   这里用一个进程 + 线程池 + 自己实现的 XXH64，把读取和计算都压在 C++ 侧。
//
// 为什么用 Win32 宽字符 API 而不是 std::filesystem：
//   实测在含非 UTF-8 文件名的目录上，std::filesystem 的窄字符转换会抛
//   "Cannot convert character sequence" 直接崩进程（真实 projects 目录触发过）。
//   Win32 的 FindFirstFileW / CreateFileW 全程宽字符，再统一转 UTF-8 输出，稳。
//
// 输出：JSON Lines，每行 {"path": "...", "size": N, "hash": "十六进制"}
// 调用：fingerprint.exe --root <目录> [--jobs 8] [--out out.jsonl] [--selftest]
//      --selftest 用 python-xxhash 的权威值校验自实现 XXH64

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <iostream>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <filesystem>
#endif

// ---------------- XXH64（自实现，避免引入第三方依赖） ----------------
static constexpr uint64_t PRIME1 = 11400714785074694791ULL;
static constexpr uint64_t PRIME2 = 14029467366897019727ULL;
static constexpr uint64_t PRIME3 = 1609587929392839161ULL;
static constexpr uint64_t PRIME4 = 9650029242287828579ULL;
static constexpr uint64_t PRIME5 = 2870177450012600261ULL;

static inline uint64_t rotl64(uint64_t x, int r) { return (x << r) | (x >> (64 - r)); }
static inline uint64_t read64(const uint8_t* p) {
    uint64_t v;
    std::memcpy(&v, p, 8);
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

// ---------------- 平台：列文件 / 读文件 ----------------
struct FileEntry {
    std::string utf8;   // 输出用（JSON 路径）
    std::wstring wide;  // 打开用（Windows）
    std::string narrow; // 打开用（非 Windows）
};

#ifdef _WIN32

static std::string wide_to_utf8(const std::wstring& w) {
    if (w.empty()) return std::string();
    int len = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()),
                                  nullptr, 0, nullptr, nullptr);
    std::string s(static_cast<size_t>(len), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()),
                        s.data(), len, nullptr, nullptr);
    return s;
}

// 命令行参数在 Windows 上来自 GetCommandLineA（ANSI/GBK），不是 UTF-8；
// 而 Python subprocess 传的又是 UTF-8 场景 —— 两种都试，取能打开的那个。
static std::wstring arg_to_wide(const std::string& s) {
    for (UINT cp : {CP_UTF8, CP_ACP}) {
        int len = MultiByteToWideChar(cp, 0, s.c_str(), static_cast<int>(s.size()),
                                      nullptr, 0);
        if (len <= 0) continue;
        std::wstring w(static_cast<size_t>(len), L'\0');
        MultiByteToWideChar(cp, 0, s.c_str(), static_cast<int>(s.size()), w.data(), len);
        if (GetFileAttributesW(w.c_str()) != INVALID_FILE_ATTRIBUTES) return w;
    }
    int len = MultiByteToWideChar(CP_ACP, 0, s.c_str(), static_cast<int>(s.size()),
                                  nullptr, 0);
    std::wstring w(static_cast<size_t>(std::max(len, 0)), L'\0');
    if (len > 0) MultiByteToWideChar(CP_ACP, 0, s.c_str(), static_cast<int>(s.size()),
                                     w.data(), len);
    return w;
}

static void collect_win(const std::wstring& dir, std::vector<FileEntry>& out, int depth = 0) {
    if (depth > 64) return;  // 防御性：符号链接环
    WIN32_FIND_DATAW fd;
    std::wstring pattern = dir + L"\\*";
    HANDLE h = FindFirstFileW(pattern.c_str(), &fd);
    if (h == INVALID_HANDLE_VALUE) return;
    do {
        std::wstring name = fd.cFileName;
        if (name == L"." || name == L"..") continue;
        std::wstring full = dir + L"\\" + name;
        if (fd.dwFileAttributes & FILE_ATTRIBUTE_DIRECTORY) {
            if (fd.dwFileAttributes & FILE_ATTRIBUTE_REPARSE_POINT) continue;
            collect_win(full, out, depth + 1);
        } else {
            FileEntry e;
            e.wide = full;
            e.utf8 = wide_to_utf8(full);
            out.push_back(std::move(e));
        }
    } while (FindNextFileW(h, &fd));
    FindClose(h);
}

static bool hash_file_win(const FileEntry& e, uint64_t& out_hash, uint64_t& out_size,
                          std::string& err) {
    HANDLE h = CreateFileW(e.wide.c_str(), GENERIC_READ,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_FLAG_SEQUENTIAL_SCAN, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        err = "cannot open";
        return false;
    }
    Xxh64 hx;
    std::vector<uint8_t> buf(1 << 20);
    uint64_t total = 0;
    DWORD got = 0;
    while (ReadFile(h, buf.data(), static_cast<DWORD>(buf.size()), &got, nullptr) && got > 0) {
        hx.update(buf.data(), got);
        total += got;
    }
    CloseHandle(h);
    out_hash = hx.digest();
    out_size = total;
    return true;
}

#else

static void collect_posix(const std::string& dir, std::vector<FileEntry>& out) {
    namespace fs = std::filesystem;
    std::error_code ec;
    for (auto it = fs::recursive_directory_iterator(dir, fs::directory_options::skip_permission_denied, ec);
         it != fs::recursive_directory_iterator(); it.increment(ec)) {
        if (ec) { ec.clear(); continue; }
        if (!it->is_regular_file(ec)) continue;
        FileEntry e;
        e.narrow = it->path().string();
        e.utf8 = e.narrow;
        out.push_back(std::move(e));
    }
}

static bool hash_file_posix(const FileEntry& e, uint64_t& out_hash, uint64_t& out_size,
                            std::string& err) {
    std::ifstream f(e.narrow, std::ios::binary);
    if (!f) { err = "cannot open"; return false; }
    Xxh64 hx;
    std::vector<char> buf(1 << 20);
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

#endif

static std::string to_hex(uint64_t v) {
    char buf[17];
    std::snprintf(buf, sizeof(buf), "%016llx", static_cast<unsigned long long>(v));
    return std::string(buf);
}

// 自检：用 python-xxhash 的权威值校验 XXH64 实现（红队要求的标准向量）。
static uint64_t hash_buffer(const std::string& s) {
    Xxh64 hx;
    hx.update(reinterpret_cast<const uint8_t*>(s.data()), s.size());
    return hx.digest();
}

static int selftest() {
    struct Case { std::string data; uint64_t want; };
    std::string seq32, seq100;
    for (int i = 0; i < 32; ++i) seq32.push_back(static_cast<char>(i));
    for (int i = 0; i < 100; ++i) seq100.push_back(static_cast<char>(i));
    const Case cases[] = {
        {"", 0xef46db3751d8e999ULL},
        {"a", 0xd24ec4f1a98c6e5bULL},
        {"abc", 0x44bc2cf5ad770999ULL},
        {"hello", 0x26c7827d889f6da3ULL},
        {"1234567890abcdef", 0x1b576a0cfae1707eULL},
        {seq32, 0xcbf59c5116ff32b4ULL},
        {seq100, 0x6ac1e58032166597ULL},
    };
    int failed = 0;
    for (const auto& c : cases) {
        uint64_t got = hash_buffer(c.data);
        if (got != c.want) {
            std::printf("FAIL len=%zu got=0x%016llx want=0x%016llx\n", c.data.size(),
                        static_cast<unsigned long long>(got),
                        static_cast<unsigned long long>(c.want));
            ++failed;
        }
    }
    if (failed == 0) std::printf("selftest: 7/7 ok\n");
    return failed == 0 ? 0 : 1;
}

int main(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--selftest") return selftest();
    }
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

    std::vector<FileEntry> files;
#ifdef _WIN32
    std::wstring wroot = arg_to_wide(root);
    collect_win(wroot, files);
#else
    collect_posix(root, files);
#endif
    std::sort(files.begin(), files.end(),
              [](const FileEntry& a, const FileEntry& b) { return a.utf8 < b.utf8; });
    std::cerr << "files: " << files.size() << ", jobs: " << jobs << "\n";

    std::vector<std::string> lines(files.size());
    std::mutex err_mu;
    std::atomic<size_t> next{0};

    auto worker = [&]() {
        while (true) {
            size_t i = next.fetch_add(1);
            if (i >= files.size()) return;
            try {
                uint64_t h = 0, sz = 0;
                std::string err;
#ifdef _WIN32
                bool ok = hash_file_win(files[i], h, sz, err);
#else
                bool ok = hash_file_posix(files[i], h, sz, err);
#endif
                if (!ok) {
                    std::lock_guard<std::mutex> lk(err_mu);
                    std::cerr << "[warn] " << files[i].utf8 << ": " << err << "\n";
                    continue;
                }
                std::string esc;
                esc.reserve(files[i].utf8.size() + 8);
                for (char c : files[i].utf8) {
                    if (c == '\\' || c == '"') esc += '\\';
                    esc += c;
                }
                lines[i] = "{\"path\":\"" + esc + "\",\"size\":" + std::to_string(sz) +
                           ",\"hash\":\"" + to_hex(h) + "\"}";
            } catch (const std::exception& e) {
                std::lock_guard<std::mutex> lk(err_mu);
                std::cerr << "[skip] 第 " << i << " 个文件无法处理：" << e.what() << "\n";
            }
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
