// Copyright 2026 The XoBrowser Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#ifndef SERVICES_NETWORK_XOBROWSER_MATCHER_H_
#define SERVICES_NETWORK_XOBROWSER_MATCHER_H_

#include <cstddef>
#include <cstdint>
#include <string_view>

namespace network::xobrowser {

// Order must match TYPES in compile_rules.py.
enum class RequestType : uint8_t {
  kScript = 0,
  kImage = 1,
  kStylesheet = 2,
  kXmlHttpRequest = 3,
  kSubdocument = 4,
  kMedia = 5,
  kFont = 6,
  kObject = 7,
  kPing = 8,
  kWebSocket = 9,
  kOther = 10,
};

// Zero-allocation matcher over an immutable little-endian XBF2 table built by
// compile_rules.py. The backing buffer must outlive the FilterMatcher.
class FilterMatcher {
 public:
  // Returns the process-wide read-only matcher compiled into .rodata.
  static const FilterMatcher& Default();

  FilterMatcher(const uint8_t* data, size_t size);

  bool is_valid() const { return valid_; }

  // Returns true if a subresource request should be blocked.
  // |url| is the full canonical URL (e.g. GURL::spec()).
  // |host| is the lowercase canonical host of |url|.
  // |after_host_offset| is the byte offset in |url| immediately after |host|
  // (or url.size() if not present).
  // |top_host| is the lowercase host of the top-level document (empty if none).
  // |third_party_fn| is computed lazily only when a rule needs it.
  bool ShouldBlock(std::string_view url,
                   std::string_view host,
                   size_t after_host_offset,
                   std::string_view top_host,
                   RequestType type,
                   bool (*third_party_fn)(void* ctx),
                   void* ctx) const;

 private:
  struct Rule;

  bool MatchesRule(const Rule& rule,
                   std::string_view url,
                   std::string_view after_host,
                   bool is_host_rule,
                   bool is_lower,
                   std::string_view top_host,
                   uint16_t type_bit,
                   int8_t* third_party_cache,
                   bool (*third_party_fn)(void* ctx),
                   void* ctx) const;

  bool valid_ = false;
  uint32_t host_bucket_mask_ = 0;
  uint32_t token_shift_ = 0;
  uint32_t host_entries_count_ = 0;
  uint32_t hosts_size_ = 0;
  uint32_t token_base_rule_ = 0;
  uint32_t token_keys_count_ = 0;
  uint32_t rules_count_ = 0;
  uint32_t text_size_ = 0;

#if defined(__clang__) && __has_attribute(annotate)
#define XOBROWSER_RAW_PTR_EXCLUSION __attribute__((annotate("raw_ptr_exclusion")))
#else
#define XOBROWSER_RAW_PTR_EXCLUSION
#endif

  XOBROWSER_RAW_PTR_EXCLUSION const uint32_t* host_offsets_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const uint32_t* host_entries_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const uint8_t* hosts_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const uint32_t* token_bits_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const uint32_t* allow_token_bits_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const uint16_t* token_offsets_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const uint32_t* token_keys_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const Rule* rules_ = nullptr;
  XOBROWSER_RAW_PTR_EXCLUSION const char* text_ = nullptr;

#undef XOBROWSER_RAW_PTR_EXCLUSION
};

}  // namespace network::xobrowser

#endif  // SERVICES_NETWORK_XOBROWSER_MATCHER_H_
