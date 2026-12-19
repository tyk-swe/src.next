// Copyright 2026 The XoBrowser Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#include "services/network/xobrowser/matcher.h"

#include <cstring>

#if !defined(XOBROWSER_FILTER_NO_EMBEDDED_DATA)
extern "C" const uint8_t kXoBrowserFilterData[];
extern "C" const uint32_t kXoBrowserFilterDataSize;
#endif

#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wunsafe-buffer-usage"
#endif

namespace network::xobrowser {

namespace {

constexpr uint32_t kMagic = 0x32464258u;  // 'XBF2'
constexpr uint32_t kVersion = 2u;
constexpr uint32_t kHeaderSize = 76u;
constexpr uint32_t kRuleSize = 12u;
constexpr uint32_t kTokenBitsWords = 2048u;
constexpr size_t kLowerStackBufferSize = 512u;

constexpr uint8_t kFlagAllow = 1u << 0;
constexpr uint8_t kFlagThird = 1u << 1;
constexpr uint8_t kFlagFirst = 1u << 2;
constexpr uint8_t kFlagLeft = 1u << 3;
constexpr uint8_t kFlagRight = 1u << 4;
constexpr uint8_t kFlagDomain = 1u << 5;

constexpr uint8_t AsciiLower(uint8_t c) {
  return (c >= 'A' && c <= 'Z') ? static_cast<uint8_t>(c + ('a' - 'A')) : c;
}

constexpr bool IsSeparatorLower(uint8_t c) {
  return !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' ||
           c == '-' || c == '.' || c == '%');
}

// Must match host_hash() in compile_rules.py.
uint32_t HostHash(std::string_view host) {
  uint32_t value = 2166136261u;
  for (size_t i = host.size(); i-- > 0;) {
    value ^= static_cast<uint8_t>(host[i]);
    value *= 16777619u;
  }
  return value ^ (value >> 16);
}

inline uint16_t ReadUnalignedU16(const uint8_t* ptr) {
  uint16_t val;
  std::memcpy(&val, ptr, sizeof(val));
  return val;
}

inline uint32_t ReadAlignedU32(const uint8_t* base, size_t off) {
  uint32_t val;
  std::memcpy(&val, base + off, sizeof(val));
  return val;
}

inline std::string_view ReadCString(const char* text,
                                    size_t text_size,
                                    size_t off) {
  if (off >= text_size) {
    return std::string_view();
  }
  const char* start = text + off;
  const char* end =
      static_cast<const char*>(std::memchr(start, '\0', text_size - off));
  return end ? std::string_view(start, static_cast<size_t>(end - start))
             : std::string_view(start, text_size - off);
}

bool HostMatchesDomain(std::string_view host, std::string_view domain) {
  if (host.size() < domain.size()) {
    return false;
  }
  const size_t offset = host.size() - domain.size();
  if (std::memcmp(host.data() + offset, domain.data(), domain.size()) != 0) {
    return false;
  }
  return offset == 0 || host[offset - 1] == '.';
}

bool MatchesDomainList(std::string_view domains, std::string_view top_host) {
  if (top_host.empty()) {
    return false;
  }
  bool has_positive = false;
  bool matched_positive = false;
  size_t pos = 0;
  while (pos <= domains.size()) {
    size_t bar = domains.find('|', pos);
    size_t end = (bar == std::string_view::npos) ? domains.size() : bar;
    std::string_view entry = domains.substr(pos, end - pos);
    if (!entry.empty()) {
      if (entry[0] == '~') {
        if (HostMatchesDomain(top_host, entry.substr(1))) {
          return false;
        }
      } else {
        has_positive = true;
        if (!matched_positive && HostMatchesDomain(top_host, entry)) {
          matched_positive = true;
        }
      }
    }
    if (bar == std::string_view::npos) {
      break;
    }
    pos = bar + 1;
  }
  return !has_positive || matched_positive;
}

// Matches a lowercase ABP-style pattern (only '*' and '^' wildcards) starting
// at position 0 of |text|. |end_anchor| requires consuming all of |text|.
bool MatchAnchored(std::string_view pattern,
                   std::string_view text,
                   bool is_lower,
                   bool end_anchor) {
  size_t p = 0;
  size_t t = 0;
  size_t star_p = std::string_view::npos;
  size_t star_t = 0;

  while (p < pattern.size()) {
    const char pc = pattern[p];
    if (pc == '*') {
      while (p < pattern.size() && pattern[p] == '*') {
        ++p;
      }
      if (p == pattern.size()) {
        return true;
      }
      star_p = p;
      star_t = t;
      continue;
    }

    bool matched = false;
    if (pc == '^') {
      if (t == text.size()) {
        ++p;
        continue;
      }
      const uint8_t tc = static_cast<uint8_t>(text[t]);
      matched = IsSeparatorLower(is_lower ? tc : AsciiLower(tc));
    } else if (t < text.size()) {
      const uint8_t tc = static_cast<uint8_t>(text[t]);
      matched = (is_lower ? tc : AsciiLower(tc)) == static_cast<uint8_t>(pc);
    }

    if (matched) {
      ++p;
      ++t;
      continue;
    }

    if (star_p != std::string_view::npos && star_t < text.size()) {
      ++star_t;
      t = star_t;
      p = star_p;
      continue;
    }
    return false;
  }

  if (!end_anchor || t == text.size()) {
    return true;
  }
  while (star_p != std::string_view::npos && star_t < text.size()) {
    ++star_t;
    t = star_t;
    p = star_p;
    while (p < pattern.size()) {
      const char pc = pattern[p];
      if (pc == '*') {
        while (p < pattern.size() && pattern[p] == '*') {
          ++p;
        }
        if (p == pattern.size()) {
          return true;
        }
        star_p = p;
        star_t = t;
        continue;
      }
      bool matched = false;
      if (pc == '^') {
        if (t == text.size()) {
          ++p;
          continue;
        }
        const uint8_t tc = static_cast<uint8_t>(text[t]);
        matched = IsSeparatorLower(is_lower ? tc : AsciiLower(tc));
      } else if (t < text.size()) {
        const uint8_t tc = static_cast<uint8_t>(text[t]);
        matched = (is_lower ? tc : AsciiLower(tc)) == static_cast<uint8_t>(pc);
      }
      if (matched) {
        ++p;
        ++t;
        continue;
      }
      break;
    }
    if (p == pattern.size() && t == text.size()) {
      return true;
    }
  }
  return false;
}

bool MatchDomainAnchored(std::string_view pattern,
                         std::string_view url,
                         bool is_lower,
                         bool end_anchor) {
  const size_t scheme_end = url.find("://");
  if (scheme_end == std::string_view::npos) {
    return false;
  }
  size_t pos = scheme_end + 3;
  const size_t authority_end = url.find_first_of("/?#", pos);
  const size_t limit =
      (authority_end == std::string_view::npos) ? url.size() : authority_end;
  while (pos < limit) {
    if (MatchAnchored(pattern, url.substr(pos), is_lower, end_anchor)) {
      return true;
    }
    const size_t dot = url.find('.', pos);
    if (dot == std::string_view::npos || dot >= limit) {
      break;
    }
    pos = dot + 1;
  }
  return false;
}

bool MatchUnanchored(std::string_view pattern,
                     std::string_view url,
                     bool is_lower,
                     bool end_anchor) {
  if (pattern.empty()) {
    return !end_anchor || url.empty();
  }
  const char first = pattern[0];
  if (first == '*') {
    return MatchAnchored(pattern, url, is_lower, end_anchor);
  }
  if (is_lower && first != '^') {
    const char* cur = url.data();
    const char* const end = cur + url.size();
    while (cur < end) {
      const char* hit =
          static_cast<const char*>(std::memchr(cur, first, static_cast<size_t>(end - cur)));
      if (!hit) {
        return false;
      }
      if (MatchAnchored(pattern,
                        std::string_view(hit, static_cast<size_t>(end - hit)),
                        /*is_lower=*/true, end_anchor)) {
        return true;
      }
      cur = hit + 1;
    }
    return false;
  }
  for (size_t i = 0; i < url.size(); ++i) {
    const uint8_t c = static_cast<uint8_t>(url[i]);
    const uint8_t lc = is_lower ? c : AsciiLower(c);
    const bool candidate = (first == '^')
                               ? IsSeparatorLower(lc)
                               : (lc == static_cast<uint8_t>(first));
    if (candidate && MatchAnchored(pattern, url.substr(i), is_lower, end_anchor)) {
      return true;
    }
  }
  return false;
}

bool CheckThirdParty(int8_t* cache,
                     bool (*third_party_fn)(void* ctx),
                     void* ctx) {
  if (*cache < 0) {
    *cache = (third_party_fn && third_party_fn(ctx)) ? 1 : 0;
  }
  return *cache == 1;
}

bool BoundsOk(uint32_t offset, uint32_t length, uint32_t total) {
  return offset <= total && length <= total - offset;
}

}  // namespace

struct FilterMatcher::Rule {
  uint32_t pattern_off;
  uint32_t domains_off;
  uint16_t type_mask;
  uint8_t flags;
  uint8_t reserved;
};

#if !defined(XOBROWSER_FILTER_NO_EMBEDDED_DATA)
// static
const FilterMatcher& FilterMatcher::Default() {
  static const FilterMatcher matcher(kXoBrowserFilterData,
                                     kXoBrowserFilterDataSize);
  return matcher;
}
#endif

FilterMatcher::FilterMatcher(const uint8_t* data, size_t size) {
  static_assert(sizeof(Rule) == kRuleSize);
  if (!data || size < kHeaderSize || (reinterpret_cast<uintptr_t>(data) & 3u)) {
    return;
  }

  const uint32_t magic = ReadAlignedU32(data, 0);
  const uint32_t version = ReadAlignedU32(data, 4);
  const uint32_t total_size = ReadAlignedU32(data, 8);
  const uint32_t host_bits = ReadAlignedU32(data, 12);
  const uint32_t token_bits = ReadAlignedU32(data, 16);
  const uint32_t host_offsets_off = ReadAlignedU32(data, 20);
  const uint32_t host_entries_off = ReadAlignedU32(data, 24);
  const uint32_t host_entries_count = ReadAlignedU32(data, 28);
  const uint32_t hosts_off = ReadAlignedU32(data, 32);
  const uint32_t hosts_size = ReadAlignedU32(data, 36);
  const uint32_t token_bits_off = ReadAlignedU32(data, 40);
  const uint32_t token_offsets_off = ReadAlignedU32(data, 44);
  const uint32_t token_keys_off = ReadAlignedU32(data, 48);
  const uint32_t token_keys_count = ReadAlignedU32(data, 52);
  const uint32_t rules_off = ReadAlignedU32(data, 56);
  const uint32_t rules_count = ReadAlignedU32(data, 60);
  const uint32_t text_off = ReadAlignedU32(data, 64);
  const uint32_t text_size = ReadAlignedU32(data, 68);
  const uint32_t allow_token_bits_off = ReadAlignedU32(data, 72);

  if (magic != kMagic || version != kVersion || total_size != size ||
      host_bits == 0 || host_bits > 20 || token_bits == 0 || token_bits > 16 ||
      text_size == 0) {
    return;
  }

  const uint32_t host_buckets = 1u << host_bits;
  const uint32_t token_buckets = 1u << token_bits;
  if (!BoundsOk(host_offsets_off, (host_buckets + 1u) * 4u, total_size) ||
      !BoundsOk(host_entries_off, host_entries_count * 4u, total_size) ||
      !BoundsOk(hosts_off, hosts_size, total_size) ||
      !BoundsOk(token_bits_off, kTokenBitsWords * 4u, total_size) ||
      !BoundsOk(allow_token_bits_off, kTokenBitsWords * 4u, total_size) ||
      !BoundsOk(token_offsets_off, (token_buckets + 1u) * 2u, total_size) ||
      !BoundsOk(token_keys_off, token_keys_count * 4u, total_size) ||
      !BoundsOk(rules_off, rules_count * kRuleSize, total_size) ||
      !BoundsOk(text_off, text_size, total_size)) {
    return;
  }
  if ((host_offsets_off & 3u) || (host_entries_off & 3u) ||
      (token_bits_off & 3u) || (allow_token_bits_off & 3u) ||
      (token_offsets_off & 1u) || (token_keys_off & 3u) || (rules_off & 3u)) {
    return;
  }

  const char* text = reinterpret_cast<const char*>(data + text_off);
  if (text[0] != '\0' || text[text_size - 1] != '\0') {
    return;
  }

  const uint16_t* token_offsets =
      reinterpret_cast<const uint16_t*>(data + token_offsets_off);
  const uint32_t token_base = token_offsets[0];
  const uint32_t token_end = token_offsets[token_buckets];
  if (token_base > rules_count || token_end != rules_count ||
      token_end - token_base != token_keys_count) {
    return;
  }

  host_bucket_mask_ = host_buckets - 1u;
  token_shift_ = 16u - token_bits;
  host_entries_count_ = host_entries_count;
  hosts_size_ = hosts_size;
  token_base_rule_ = token_base;
  token_keys_count_ = token_keys_count;
  rules_count_ = rules_count;
  text_size_ = text_size;

  host_offsets_ = reinterpret_cast<const uint32_t*>(data + host_offsets_off);
  host_entries_ = reinterpret_cast<const uint32_t*>(data + host_entries_off);
  hosts_ = data + hosts_off;
  token_bits_ = reinterpret_cast<const uint32_t*>(data + token_bits_off);
  allow_token_bits_ =
      reinterpret_cast<const uint32_t*>(data + allow_token_bits_off);
  token_offsets_ = token_offsets;
  token_keys_ = reinterpret_cast<const uint32_t*>(data + token_keys_off);
  rules_ = reinterpret_cast<const Rule*>(data + rules_off);
  text_ = text;
  valid_ = true;
}

bool FilterMatcher::MatchesRule(const Rule& rule,
                                std::string_view url,
                                std::string_view after_host,
                                bool is_host_rule,
                                bool is_lower,
                                std::string_view top_host,
                                uint16_t type_bit,
                                int8_t* third_party_cache,
                                bool (*third_party_fn)(void* ctx),
                                void* ctx) const {
  if (!(rule.type_mask & type_bit)) {
    return false;
  }
  const uint8_t flags = rule.flags;
  if ((flags & kFlagThird) &&
      !CheckThirdParty(third_party_cache, third_party_fn, ctx)) {
    return false;
  }
  if ((flags & kFlagFirst) &&
      CheckThirdParty(third_party_cache, third_party_fn, ctx)) {
    return false;
  }
  if (rule.domains_off != 0) {
    if (rule.domains_off >= text_size_ ||
        !MatchesDomainList(ReadCString(text_, text_size_, rule.domains_off),
                           top_host)) {
      return false;
    }
  }
  if (rule.pattern_off >= text_size_) {
    return false;
  }
  const bool end_anchor = (flags & kFlagRight) != 0;
  const std::string_view pattern =
      ReadCString(text_, text_size_, rule.pattern_off);
  if (is_host_rule) {
    return MatchAnchored(pattern, after_host, is_lower, end_anchor);
  }
  if (flags & kFlagLeft) {
    return MatchAnchored(pattern, url, is_lower, end_anchor);
  }
  if (flags & kFlagDomain) {
    return MatchDomainAnchored(pattern, url, is_lower, end_anchor);
  }
  return MatchUnanchored(pattern, url, is_lower, end_anchor);
}

bool FilterMatcher::ShouldBlock(std::string_view url,
                                std::string_view host,
                                size_t after_host_offset,
                                std::string_view top_host,
                                RequestType type,
                                bool (*third_party_fn)(void* ctx),
                                void* ctx) const {
  if (!valid_ || url.empty()) {
    return false;
  }
  const uint16_t type_bit =
      static_cast<uint16_t>(1u << static_cast<uint8_t>(type));
  int8_t third_party_cache = -1;
  bool blocked = false;

  // Lowercase once into a small stack buffer when possible to avoid repeating
  // AsciiLower across the sliding token window and every candidate rule.
  char lower_buf[kLowerStackBufferSize];
  std::string_view match_url = url;
  bool is_lower = false;
  if (url.size() <= kLowerStackBufferSize) {
    for (size_t i = 0; i < url.size(); ++i) {
      lower_buf[i] = static_cast<char>(AsciiLower(static_cast<uint8_t>(url[i])));
    }
    match_url = std::string_view(lower_buf, url.size());
    is_lower = true;
  }
  const std::string_view after_host =
      (after_host_offset <= match_url.size())
          ? match_url.substr(after_host_offset)
          : std::string_view();

  // Walk host and parent domain labels (e.g. a.b.example.com -> b.example.com
  // -> example.com). Once blocked, keep checking only for exception rules.
  std::string_view suffix = host;
  while (true) {
    const size_t dot = suffix.find('.');
    if (dot == std::string_view::npos) {
      break;
    }
    const uint32_t h = HostHash(suffix);
    const uint32_t bucket = h & host_bucket_mask_;
    const uint32_t tag = h & 0xff000000u;
    const uint32_t begin = host_offsets_[bucket];
    const uint32_t end = host_offsets_[bucket + 1u];
    if (end <= host_entries_count_) {
      for (uint32_t i = begin; i < end; ++i) {
        const uint32_t entry = host_entries_[i];
        if ((entry & 0xff000000u) != tag) {
          continue;
        }
        const uint32_t pos = entry & 0x00ffffffu;
        if (pos >= hosts_size_) {
          continue;
        }
        const uint8_t name_len = hosts_[pos];
        if (name_len != suffix.size() || pos + 1u + name_len >= hosts_size_) {
          continue;
        }
        if (std::memcmp(hosts_ + pos + 1u, suffix.data(), name_len) != 0) {
          continue;
        }
        const uint32_t kind_pos = pos + 1u + name_len;
        const uint8_t kind = hosts_[kind_pos];
        if (kind == 0) {
          blocked = true;
        } else if (kind == 1) {
          if (!blocked &&
              CheckThirdParty(&third_party_cache, third_party_fn, ctx)) {
            blocked = true;
          }
        } else if (kind == 2 && kind_pos + 5u <= hosts_size_) {
          const uint32_t start = ReadUnalignedU16(hosts_ + kind_pos + 1u);
          const uint32_t count = ReadUnalignedU16(hosts_ + kind_pos + 3u);
          if (start + count <= rules_count_) {
            for (uint32_t r = start; r < start + count; ++r) {
              const Rule& rule = rules_[r];
              const bool is_allow = (rule.flags & kFlagAllow) != 0;
              if (blocked && !is_allow) {
                continue;
              }
              if (MatchesRule(rule, match_url, after_host, /*is_host_rule=*/true,
                              is_lower, top_host, type_bit, &third_party_cache,
                              third_party_fn, ctx)) {
                if (is_allow) {
                  return false;
                }
                blocked = true;
              }
            }
          }
        }
      }
    }
    suffix.remove_prefix(dot + 1);
  }

  // Scan every lowercase 4-byte window of |match_url| through an 8 KiB L1
  // bitset. Once blocked, switch to allow_token_bits_ to skip block-only hits.
  if (match_url.size() >= 4 && token_keys_count_ > 0) {
    const uint32_t* active_bits = blocked ? allow_token_bits_ : token_bits_;
    auto byte_at = [&](size_t idx) -> uint32_t {
      const uint8_t c = static_cast<uint8_t>(match_url[idx]);
      return static_cast<uint32_t>(is_lower ? c : AsciiLower(c));
    };
    uint32_t key = (byte_at(0) << 16) | (byte_at(1) << 8) | byte_at(2);
    for (size_t i = 3; i < match_url.size(); ++i) {
      key = (key << 8) | byte_at(i);
      const uint32_t h = (key * 2654435761u) >> 16;
      const uint32_t word = active_bits[h >> 5];
      if (!(word & (1u << (h & 31)))) {
        continue;
      }
      const uint32_t bucket = h >> token_shift_;
      const uint32_t begin = token_offsets_[bucket];
      const uint32_t end = token_offsets_[bucket + 1u];
      if (begin < token_base_rule_ || end > rules_count_) {
        continue;
      }
      for (uint32_t r = begin; r < end; ++r) {
        if (token_keys_[r - token_base_rule_] != key) {
          continue;
        }
        const Rule& rule = rules_[r];
        const bool is_allow = (rule.flags & kFlagAllow) != 0;
        if (blocked && !is_allow) {
          continue;
        }
        if (MatchesRule(rule, match_url, after_host, /*is_host_rule=*/false,
                        is_lower, top_host, type_bit, &third_party_cache,
                        third_party_fn, ctx)) {
          if (is_allow) {
            return false;
          }
          blocked = true;
          active_bits = allow_token_bits_;
        }
      }
    }
  }

  return blocked;
}

}  // namespace network::xobrowser

#if defined(__clang__)
#pragma clang diagnostic pop
#endif
