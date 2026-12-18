// Exercise the browser's actual shared-memory implementation on Nougat.
#include "base/android/linker/ashmem.h"

#include <sys/mman.h>
#include <unistd.h>

#include <cassert>
#include <cstdio>
#include <cstring>

int main() {
  constexpr size_t size = 4096;
  constexpr char text[] = "XoBrowser";
  const int fd = SharedMemoryRegionCreate("XoBrowser test", size);
  assert(fd >= 0);
  assert(SharedMemoryRegionSetProtectionFlags(fd, PROT_READ | PROT_WRITE) == 0);
  void* writer = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
  assert(writer != MAP_FAILED);
  std::memcpy(writer, text, sizeof(text));

  // A second descriptor models the copy handed to another process.
  const int copy = dup(fd);
  assert(copy >= 0);
  assert(SharedMemoryRegionSetProtectionFlags(fd, PROT_READ) == 0);
  assert(SharedMemoryRegionGetProtectionFlags(copy) == PROT_READ);
  void* reader = mmap(nullptr, size, PROT_READ, MAP_SHARED, copy, 0);
  assert(reader != MAP_FAILED && std::memcmp(reader, text, sizeof(text)) == 0);
  assert(mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_SHARED, copy, 0) ==
         MAP_FAILED);
  assert(munmap(reader, size) == 0);
  assert(munmap(writer, size) == 0);
  assert(close(copy) == 0);
  assert(close(fd) == 0);
  std::puts("PASS shared memory write, read and read-only protection");
}
