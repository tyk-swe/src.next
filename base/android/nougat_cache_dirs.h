// Copyright 2027 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#ifndef BASE_ANDROID_NOUGAT_CACHE_DIRS_H_
#define BASE_ANDROID_NOUGAT_CACHE_DIRS_H_

#include <fcntl.h>
#include <stdint.h>
#include <sys/stat.h>
#include <sys/xattr.h>
#include <unistd.h>

namespace base::android::internal {

// Android 7.1 installd remembers the inode of each cache directory. Clearing
// app data can leave these two attributes pointing to reused inodes, such as
// app_chrome. On a subsequent package update installd empties whichever child
// now has the recorded code_cache inode. Only correct existing, well-formed
// attributes on our own directory. Never create, move or delete any data here.
inline void RepairNougatCacheInodes(int app_dir) {
  struct stat parent;
  if (fstat(app_dir, &parent) != 0 || !S_ISDIR(parent.st_mode) ||
      parent.st_uid != getuid()) {
    return;
  }
  constexpr struct {
    const char* directory;
    const char* attribute;
  } caches[] = {{"cache", "user.inode_cache"},
                {"code_cache", "user.inode_code_cache"}};
  for (const auto& cache : caches) {
    uint64_t recorded;
    if (fgetxattr(app_dir, cache.attribute, &recorded, sizeof(recorded)) !=
        sizeof(recorded)) {
      continue;
    }
    struct stat child;
    if (fstatat(app_dir, cache.directory, &child, AT_SYMLINK_NOFOLLOW) != 0 ||
        !S_ISDIR(child.st_mode) || child.st_uid != parent.st_uid ||
        child.st_dev != parent.st_dev || child.st_ino == 0 ||
        child.st_ino == recorded) {
      continue;
    }
    // The package manager stores a native-endian 64-bit inode, even on ARM32.
    // A vendor may disallow updates to these fields. Startup must still work.
    const uint64_t current = child.st_ino;
    fsetxattr(app_dir, cache.attribute, &current, sizeof(current), XATTR_REPLACE);
  }
}

}  // namespace base::android::internal

#endif  // BASE_ANDROID_NOUGAT_CACHE_DIRS_H_
