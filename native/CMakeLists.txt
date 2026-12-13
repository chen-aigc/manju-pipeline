cmake_minimum_required(VERSION 3.20)
project(manju_native CXX)

# 只开 -O2：管线里的热活是 IO + 哈希，不是数值计算，-O2 已经到磁盘上限
set(CMAKE_CXX_STANDARD 17)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
if (MSVC)
  add_compile_options(/O2 /EHsc)
else()
  add_compile_options(-O2 -Wall -Wextra)
endif()

add_executable(fingerprint fingerprint/fp.cpp)
target_compile_definitions(fingerprint PRIVATE NOMINMAX)

add_executable(vdb vectordb/vdb.cpp)
target_compile_definitions(vdb PRIVATE NOMINMAX)

# Windows 上静态链接运行库，拷到别的机器也能跑（不需要装 MSYS2）
if (MINGW)
  target_link_options(fingerprint PRIVATE -static -static-libgcc -static-libstdc++)
  target_link_options(vdb PRIVATE -static -static-libgcc -static-libstdc++)
endif()
