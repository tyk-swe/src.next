// Copyright 2020 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#include "third_party/blink/renderer/platform/widget/compositing/layer_tree_settings.h"

#include "base/test/scoped_amount_of_physical_memory_override.h"
#include "build/build_config.h"
#include "testing/gtest/include/gtest/gtest.h"

namespace blink {

#if BUILDFLAG(IS_ANDROID) && defined(ARCH_CPU_ARMEL)
TEST(LayerTreeSettings, CompactDisplaysUsePhysicalPixelsInBothOrientations) {
  base::test::ScopedAmountOfPhysicalMemoryOverride memory(base::GiBU(2));
  const auto limit = [](gfx::Size size, float scale) {
    return GetGpuMemoryPolicy(cc::ManagedMemoryPolicy(256), size, scale)
        .bytes_limit_when_visible;
  };
  constexpr size_t kCompactLimit = 64u * 1024u * 1024u;
  EXPECT_EQ(kCompactLimit, limit(gfx::Size(480, 854), 1.f));
  EXPECT_EQ(kCompactLimit, limit(gfx::Size(569, 320), 1.5f));
  EXPECT_GT(limit(gfx::Size(360, 640), 2.f), kCompactLimit);
  EXPECT_GT(limit(gfx::Size(480, 1280), 1.f), kCompactLimit);
  EXPECT_GT(limit(gfx::Size(), 1.f), kCompactLimit);
}
#endif

// Verify desktop memory limit calculations.
#if !BUILDFLAG(IS_ANDROID)
TEST(LayerTreeSettings, IgnoreGivenMemoryPolicy) {
  auto policy =
      GetGpuMemoryPolicy(cc::ManagedMemoryPolicy(256), gfx::Size(), 1.f);
  EXPECT_EQ(512u * 1024u * 1024u, policy.bytes_limit_when_visible);
  EXPECT_EQ(gpu::MemoryAllocation::CUTOFF_ALLOW_NICE_TO_HAVE,
            policy.priority_cutoff_when_visible);
}

TEST(LayerTreeSettings, LargeScreensUseMoreMemory) {
  auto policy = GetGpuMemoryPolicy(cc::ManagedMemoryPolicy(256),
                                   gfx::Size(4096, 2160), 1.f);
  EXPECT_EQ(977272832u, policy.bytes_limit_when_visible);
  EXPECT_EQ(gpu::MemoryAllocation::CUTOFF_ALLOW_NICE_TO_HAVE,
            policy.priority_cutoff_when_visible);

  policy = GetGpuMemoryPolicy(cc::ManagedMemoryPolicy(256),
                              gfx::Size(2056, 1329), 2.f);
  EXPECT_EQ(1152u * 1024u * 1024u, policy.bytes_limit_when_visible);
  EXPECT_EQ(gpu::MemoryAllocation::CUTOFF_ALLOW_NICE_TO_HAVE,
            policy.priority_cutoff_when_visible);
}
#endif

}  // namespace blink
