// Copyright 2026 The XoBrowser Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#include "services/network/xobrowser/matcher.h"

#include <array>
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
// Reverse FNV-1a, as in host_hash() in compile_rules.py.
constexpr uint32_t kHashSeed = 2166136261u;
constexpr uint32_t kHashPrime = 16777619u;

constexpr uint8_t kFlagAllow = 1u << 0;
constexpr uint8_t kFlagThird = 1u << 1;
constexpr uint8_t kFlagFirst = 1u << 2;
constexpr uint8_t kFlagLeft = 1u << 3;
constexpr uint8_t kFlagRight = 1u << 4;
constexpr uint8_t kFlagDomain = 1u << 5;
constexpr uint8_t kFlagLiteral = 1u << 6;
constexpr uint8_t kFlagLargeId = 1u << 7;

constexpr uint8_t AsciiLower(uint8_t c) {
  return (c >= 'A' && c <= 'Z') ? static_cast<uint8_t>(c + ('a' - 'A')) : c;
}

constexpr bool IsSeparatorLower(uint8_t c) {
  return !((c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '_' ||
           c == '-' || c == '.' || c == '%');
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

bool MayMatchDomainSuffix(std::string_view top_host,
                          const char* bits,
                          uint32_t size) {
  auto contains = [&](uint32_t v) {
    const uint8_t byte = static_cast<uint8_t>(bits[(v >> 3) & (size - 1)]);
    return (byte & (1u << (v & 7))) != 0;
  };
  uint32_t hash = kHashSeed;
  for (size_t i = top_host.size(); i > 0;) {
    --i;
    hash = (hash ^ static_cast<uint8_t>(top_host[i])) * kHashPrime;
    if (i && top_host[i - 1] != '.') {
      continue;
    }
    const uint32_t h = hash ^ (hash >> 16);
    if (contains(h) && contains(h >> 16)) {
      return true;
    }
  }
  return false;
}

bool MatchesDomainList(const char* text,
                       uint32_t text_size,
                       uint32_t offset,
                       std::string_view top_host) {
  if (top_host.empty() || !offset || offset >= text_size) {
    return false;
  }
  // See intern_domains in compile_rules.py. A Bloom hit still requires
  // checking the full domain list, so collisions cannot change decisions.
  const uint8_t header = static_cast<uint8_t>(text[offset - 1]);
  constexpr uint8_t kHasExclusions = 1u << 6;
  constexpr uint8_t kHasInclusions = 1u << 7;
  if (header) {
    const uint32_t shift = header & 63u;
    if (shift > 13 || offset <= (1u << shift)) {
      return false;
    }
    const uint32_t size = 1u << shift;
    const char* bits = text + offset - 1 - size;
    if (!MayMatchDomainSuffix(top_host, bits, size)) {
      // Pure exclusion lists apply on a miss.
      return !(header & kHasInclusions);
    }
  }
  const std::string_view domains = ReadCString(text, text_size, offset);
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
          if (header && !(header & kHasExclusions)) {
            return true;
          }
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

// ABP "*" consumes any run of bytes. "^" consumes a separator or matches at
// end-of-input. For an unanchored rule, begin with an implicit leading "*".
// Backtrack to the latest wildcard, never to every earlier candidate prefix.
// In particular, repeated "/stats.php?" with no trailing "http" must not
// repeatedly rescan the remaining URL in "/stats.php?*http".
bool MatchPattern(std::string_view pattern,
                  std::string_view text,
                  bool is_lower,
                  bool end_anchor,
                  bool search = false) {
  size_t p = 0;
  size_t t = 0;
  size_t star_p = search ? 0 : std::string_view::npos;
  size_t star_t = 0;
  for (;;) {
    if (p == pattern.size()) {
      if (!end_anchor || t == text.size()) {
        return true;
      }
    } else {
      const uint8_t pc = static_cast<uint8_t>(pattern[p]);
      if (pc == '*') {
        if (++p == pattern.size()) {
          return true;
        }
        star_p = p;
        star_t = t;
        continue;
      }
      if (t == text.size()) {
        if (pc == '^') {
          ++p;
          continue;
        }
      } else {
        const uint8_t tc = static_cast<uint8_t>(text[t]);
        const uint8_t lower = is_lower ? tc : AsciiLower(tc);
        if (pc == '^' ? IsSeparatorLower(lower) : pc == lower) {
          ++p;
          ++t;
          continue;
        }
      }
    }
    if (star_p == std::string_view::npos || star_t == text.size()) {
      return false;
    }
    p = star_p;
    t = ++star_t;
  }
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
  std::string_view authority = url.substr(pos);
  authority = authority.substr(0, authority.find_first_of("/?#"));
  // Dots in credentials must not be interpreted as host label boundaries.
  const size_t at = authority.rfind('@');
  if (at != std::string_view::npos) {
    authority.remove_prefix(at + 1);
    pos += at + 1;
  }
  while (!authority.empty()) {
    if (MatchPattern(pattern, url.substr(pos), is_lower, end_anchor)) {
      return true;
    }
    const size_t dot = authority.find('.');
    if (dot == std::string_view::npos) {
      break;
    }
    pos += dot + 1;
    authority.remove_prefix(dot + 1);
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

bool BoundsOk(uint32_t offset,
              uint32_t count,
              uint32_t total,
              uint32_t stride = 1) {
  return offset <= total && count <= (total - offset) / stride;
}

}  // namespace

struct FilterMatcher::Rule {
  uint32_t pattern_off;
  uint32_t domains_off;
  uint16_t type_mask;
  uint8_t flags;
  // Initial path byte for host rules, otherwise the literal token offset
  // or the low byte of a whole-URL rule's cache ID.
  uint8_t lookup;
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
      !BoundsOk(host_entries_off, host_entries_count, total_size, 4u) ||
      !BoundsOk(hosts_off, hosts_size, total_size) ||
      !BoundsOk(token_bits_off, kTokenBitsWords * 4u, total_size) ||
      !BoundsOk(allow_token_bits_off, kTokenBitsWords * 4u, total_size) ||
      !BoundsOk(token_offsets_off, (token_buckets + 1u) * 2u, total_size) ||
      !BoundsOk(token_keys_off, token_keys_count, total_size, 4u) ||
      !BoundsOk(rules_off, rules_count, total_size, kRuleSize) ||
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
  if (!(rule.type_mask & type_bit) || rule.pattern_off >= text_size_) {
    return false;
  }
  const uint8_t flags = rule.flags;
  const bool end_anchor = (flags & kFlagRight) != 0;
  if (rule.pattern_off != 0 || end_anchor) {
    const std::string_view pattern =
        ReadCString(text_, text_size_, rule.pattern_off);
    if (is_host_rule) {
      if (!MatchPattern(pattern, after_host, is_lower, end_anchor)) {
        return false;
      }
    } else if (flags & kFlagLiteral) {
      // |url| already starts at the only possible position for this token.
      if (url.size() < pattern.size() ||
          (end_anchor && url.size() != pattern.size()) ||
          (is_lower ? url.substr(0, pattern.size()) != pattern
                    : !MatchPattern(pattern, url, false, end_anchor))) {
        return false;
      }
    } else if (flags & kFlagDomain) {
      if (!MatchDomainAnchored(pattern, url, is_lower, end_anchor)) {
        return false;
      }
    } else if (!MatchPattern(pattern, url, is_lower, end_anchor,
                             /*search=*/!(flags & kFlagLeft))) {
      return false;
    }
  }

  // A token or host hit is usually a false positive. Defer both the optional
  // domain list and the registry lookup until we have a real pattern match.
  if (rule.domains_off != 0 &&
      !MatchesDomainList(text_, text_size_, rule.domains_off, top_host)) {
    return false;
  }
  if ((flags & kFlagThird) &&
      !CheckThirdParty(third_party_cache, third_party_fn, ctx)) {
    return false;
  }
  if ((flags & kFlagFirst) &&
      CheckThirdParty(third_party_cache, third_party_fn, ctx)) {
    return false;
  }
  return true;
}

bool FilterMatcher::ShouldBlock(std::string_view url,
                                std::string_view host,
                                size_t after_host_offset,
                                std::string_view top_host,
                                RequestType type,
                                bool (*third_party_fn)(void* ctx),
                                void* ctx) const {
  if (!valid_ || url.empty() || type > RequestType::kOther) {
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

  // Canonical URLs can retain a trailing DNS root dot. The after-host
  // offset still includes it, so path rules continue to see the same path.
  if (!host.empty() && host.back() == '.') {
    host.remove_suffix(1);
  }
  if (!top_host.empty() && top_host.back() == '.') {
    top_host.remove_suffix(1);
  }

  // Build the reverse FNV-1a hash (host_hash in compile_rules.py) once,
  // looking up each complete suffix at a label boundary. The host index
  // contains only names with at least two labels.
  uint32_t hash = kHashSeed;
  bool has_dot = false;
  for (size_t start_label = host.size(); start_label > 0;) {
    --start_label;
    const uint8_t c = static_cast<uint8_t>(host[start_label]);
    hash = (hash ^ c) * kHashPrime;
    has_dot |= c == '.';
    if (!has_dot || (start_label && host[start_label - 1] != '.')) {
      continue;
    }
    const std::string_view suffix = host.substr(start_label);
    const uint32_t h = hash ^ (hash >> 16);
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
            const uint8_t path_tag =
                after_host.size() >= 2 && after_host[0] == '/'
                    ? AsciiLower(static_cast<uint8_t>(after_host[1]))
                    : 0;
            for (uint32_t r = start; r < start + count; ++r) {
              const Rule& rule = rules_[r];
              const bool is_allow = (rule.flags & kFlagAllow) != 0;
              if ((blocked && !is_allow) ||
                  (rule.lookup && rule.lookup != path_tag)) {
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
  }

  // Scan every lowercase 4-byte window of |match_url| through an 8 KiB L1
  // bitset. Once blocked, switch to allow_token_bits_ to skip block-only hits.
  if (match_url.size() >= 4 && token_keys_count_ > 0) {
    // One bit per whole-URL pattern. See Index.token_index. Literal rules
    // must still be checked at each occurrence until one actually matches.
    std::array<uint32_t, 16> examined{};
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
        std::string_view candidate = match_url;
        if (rule.flags & kFlagLiteral) {
          const size_t token_pos = i - 3;
          if (rule.lookup > token_pos) {
            continue;
          }
          candidate.remove_prefix(token_pos - rule.lookup);
        } else {
          const uint32_t id =
              rule.lookup + ((rule.flags & kFlagLargeId) ? 256u : 0u);
          if (id) {
            const uint32_t bit = 1u << (id & 31);
            if (examined[id >> 5] & bit) {
              continue;
            }
            examined[id >> 5] |= bit;
          }
        }
        if (MatchesRule(rule, candidate, after_host, /*is_host_rule=*/false,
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
