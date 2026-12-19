// Copyright 2026 The XoBrowser Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#include "services/network/xobrowser/matcher.h"

#if !defined(XOBROWSER_FILTER_NO_EMBEDDED_DATA)
extern "C" const uint8_t kXoBrowserFilterData[];
extern "C" const uint32_t kXoBrowserFilterDataSize;
#endif

namespace network::xobrowser {

namespace {

constexpr uint32_t kMagic = 0x31464258u;  // 'XBF1'
constexpr uint32_t kVersion = 1u;
constexpr uint32_t kHeaderSize = 72u;
constexpr uint32_t kRuleSize = 12u;
constexpr uint32_t kTokenBitsWords = 2048u;

constexpr uint8_t kFlagAllow = 1u << 0;
constexpr uint8_t kFlagThird = 1u << 1;
constexpr uint8_t kFlagFirst = 1u << 2;
constexpr uint8_t kFlagLeft = 1u << 3;
constexpr uint8_t kFlagRight = 1u << 4;
constexpr uint8_t kFlagDomain = 1u << 5;

constexpr uint8_t AsciiLower(uint8_t c) {
  return (c >= 'A' && c <= 'Z') ? static_cast<uint8_t>(c + ('a' - 'A')) : c;
}

constexpr bool IsSeparator(uint8_t c) {
  c = AsciiLower(c);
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

uint8_t ReadU8(std::string_view buf, size_t off) {
  return static_cast<uint8_t>(buf[off]);
}

uint16_t ReadU16(std::string_view buf, size_t off) {
  return static_cast<uint16_t>(ReadU8(buf, off) |
                               (static_cast<uint16_t>(ReadU8(buf, off + 1)) << 8));
}

uint32_t ReadU32(std::string_view buf, size_t off) {
  return static_cast<uint32_t>(ReadU8(buf, off)) |
         (static_cast<uint32_t>(ReadU8(buf, off + 1)) << 8) |
         (static_cast<uint32_t>(ReadU8(buf, off + 2)) << 16) |
         (static_cast<uint32_t>(ReadU8(buf, off + 3)) << 24);
}

std::string_view ReadCString(std::string_view text, size_t off) {
  if (off >= text.size()) {
    return std::string_view();
  }
  const size_t end = text.find('\0', off);
  return (end == std::string_view::npos) ? text.substr(off)
                                         : text.substr(off, end - off);
}

bool HostMatchesDomain(std::string_view host, std::string_view domain) {
  if (host.size() < domain.size()) {
    return false;
  }
  const size_t offset = host.size() - domain.size();
  if (host.substr(offset) != domain) {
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
      matched = IsSeparator(static_cast<uint8_t>(text[t]));
    } else if (t < text.size()) {
      matched = AsciiLower(static_cast<uint8_t>(text[t])) ==
                static_cast<uint8_t>(pc);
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
        matched = IsSeparator(static_cast<uint8_t>(text[t]));
      } else if (t < text.size()) {
        matched = AsciiLower(static_cast<uint8_t>(text[t])) ==
                  static_cast<uint8_t>(pc);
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
    if (MatchAnchored(pattern, url.substr(pos), end_anchor)) {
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
                     bool end_anchor) {
  if (pattern.empty()) {
    return !end_anchor || url.empty();
  }
  const char first = pattern[0];
  if (first == '*') {
    return MatchAnchored(pattern, url, end_anchor);
  }
  for (size_t i = 0; i < url.size(); ++i) {
    const uint8_t c = static_cast<uint8_t>(url[i]);
    const bool candidate = (first == '^')
                               ? IsSeparator(c)
                               : (AsciiLower(c) == static_cast<uint8_t>(first));
    if (candidate && MatchAnchored(pattern, url.substr(i), end_anchor)) {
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
  if (!data || size < kHeaderSize) {
    return;
  }
#if defined(__clang__)
#pragma clang diagnostic push
#pragma clang diagnostic ignored "-Wunsafe-buffer-usage"
#endif
  const std::string_view buf(reinterpret_cast<const char*>(data), size);
#if defined(__clang__)
#pragma clang diagnostic pop
#endif

  const uint32_t magic = ReadU32(buf, 0);
  const uint32_t version = ReadU32(buf, 4);
  const uint32_t total_size = ReadU32(buf, 8);
  const uint32_t host_bits = ReadU32(buf, 12);
  const uint32_t token_bits = ReadU32(buf, 16);
  const uint32_t host_offsets_off = ReadU32(buf, 20);
  const uint32_t host_entries_off = ReadU32(buf, 24);
  const uint32_t host_entries_count = ReadU32(buf, 28);
  const uint32_t hosts_off = ReadU32(buf, 32);
  const uint32_t hosts_size = ReadU32(buf, 36);
  const uint32_t token_bits_off = ReadU32(buf, 40);
  const uint32_t token_offsets_off = ReadU32(buf, 44);
  const uint32_t token_keys_off = ReadU32(buf, 48);
  const uint32_t token_keys_count = ReadU32(buf, 52);
  const uint32_t rules_off = ReadU32(buf, 56);
  const uint32_t rules_count = ReadU32(buf, 60);
  const uint32_t text_off = ReadU32(buf, 64);
  const uint32_t text_size = ReadU32(buf, 68);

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
      !BoundsOk(token_offsets_off, (token_buckets + 1u) * 2u, total_size) ||
      !BoundsOk(token_keys_off, token_keys_count * 4u, total_size) ||
      !BoundsOk(rules_off, rules_count * kRuleSize, total_size) ||
      !BoundsOk(text_off, text_size, total_size)) {
    return;
  }
  if ((host_offsets_off & 3u) || (host_entries_off & 3u) ||
      (token_bits_off & 3u) || (token_offsets_off & 1u) ||
      (token_keys_off & 3u) || (rules_off & 3u)) {
    return;
  }

  const std::string_view text = buf.substr(text_off, text_size);
  if (text[0] != '\0' || text[text_size - 1] != '\0') {
    return;
  }

  const uint32_t token_base = ReadU16(buf, token_offsets_off);
  const uint32_t token_end =
      ReadU16(buf, token_offsets_off + token_buckets * 2u);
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

  data_ = buf;
  host_offsets_off_ = host_offsets_off;
  host_entries_off_ = host_entries_off;
  hosts_off_ = hosts_off;
  token_bits_off_ = token_bits_off;
  token_offsets_off_ = token_offsets_off;
  token_keys_off_ = token_keys_off;
  rules_off_ = rules_off;
  text_off_ = text_off;
  valid_ = true;
}

bool FilterMatcher::MatchesRule(size_t rule_index,
                                std::string_view url,
                                std::string_view after_host,
                                bool is_host_rule,
                                std::string_view top_host,
                                uint16_t type_bit,
                                int8_t* third_party_cache,
                                bool (*third_party_fn)(void* ctx),
                                void* ctx) const {
  const size_t rule_off = rules_off_ + rule_index * kRuleSize;
  const uint16_t type_mask = ReadU16(data_, rule_off + 8u);
  if (!(type_mask & type_bit)) {
    return false;
  }
  const uint8_t flags = ReadU8(data_, rule_off + 10u);
  if ((flags & kFlagThird) &&
      !CheckThirdParty(third_party_cache, third_party_fn, ctx)) {
    return false;
  }
  if ((flags & kFlagFirst) &&
      CheckThirdParty(third_party_cache, third_party_fn, ctx)) {
    return false;
  }
  const std::string_view text = data_.substr(text_off_, text_size_);
  const uint32_t domains_off = ReadU32(data_, rule_off + 4u);
  if (domains_off != 0) {
    if (domains_off >= text_size_ ||
        !MatchesDomainList(ReadCString(text, domains_off), top_host)) {
      return false;
    }
  }
  const uint32_t pattern_off = ReadU32(data_, rule_off);
  if (pattern_off >= text_size_) {
    return false;
  }
  const bool end_anchor = (flags & kFlagRight) != 0;
  const std::string_view pattern = ReadCString(text, pattern_off);
  if (is_host_rule) {
    return MatchAnchored(pattern, after_host, end_anchor);
  }
  if (flags & kFlagLeft) {
    return MatchAnchored(pattern, url, end_anchor);
  }
  if (flags & kFlagDomain) {
    return MatchDomainAnchored(pattern, url, end_anchor);
  }
  return MatchUnanchored(pattern, url, end_anchor);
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
  const std::string_view hosts = data_.substr(hosts_off_, hosts_size_);
  const uint16_t type_bit =
      static_cast<uint16_t>(1u << static_cast<uint8_t>(type));
  const std::string_view after_host =
      (after_host_offset <= url.size()) ? url.substr(after_host_offset)
                                        : std::string_view();
  int8_t third_party_cache = -1;
  bool blocked = false;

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
    const uint32_t begin = ReadU32(data_, host_offsets_off_ + bucket * 4u);
    const uint32_t end = ReadU32(data_, host_offsets_off_ + (bucket + 1u) * 4u);
    if (end <= host_entries_count_) {
      for (uint32_t i = begin; i < end; ++i) {
        const uint32_t entry = ReadU32(data_, host_entries_off_ + i * 4u);
        if ((entry & 0xff000000u) != tag) {
          continue;
        }
        const uint32_t pos = entry & 0x00ffffffu;
        if (pos >= hosts_size_) {
          continue;
        }
        const uint8_t name_len = ReadU8(hosts, pos);
        if (name_len != suffix.size() || pos + 1u + name_len >= hosts_size_) {
          continue;
        }
        if (hosts.substr(pos + 1u, name_len) != suffix) {
          continue;
        }
        const uint32_t kind_pos = pos + 1u + name_len;
        const uint8_t kind = ReadU8(hosts, kind_pos);
        if (kind == 0) {
          blocked = true;
        } else if (kind == 1) {
          if (!blocked &&
              CheckThirdParty(&third_party_cache, third_party_fn, ctx)) {
            blocked = true;
          }
        } else if (kind == 2 && kind_pos + 5u <= hosts_size_) {
          const uint32_t start = ReadU16(hosts, kind_pos + 1u);
          const uint32_t count = ReadU16(hosts, kind_pos + 3u);
          if (start + count <= rules_count_) {
            for (uint32_t r = start; r < start + count; ++r) {
              const uint8_t flags =
                  ReadU8(data_, rules_off_ + r * kRuleSize + 10u);
              const bool is_allow = (flags & kFlagAllow) != 0;
              if (blocked && !is_allow) {
                continue;
              }
              if (MatchesRule(r, url, after_host, /*is_host_rule=*/true,
                              top_host, type_bit, &third_party_cache,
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

  // Scan every lowercase 4-byte window of |url| through the 8 KiB L1 bitset.
  if (url.size() >= 4 && token_keys_count_ > 0) {
    uint32_t key =
        (static_cast<uint32_t>(AsciiLower(static_cast<uint8_t>(url[0]))) << 16) |
        (static_cast<uint32_t>(AsciiLower(static_cast<uint8_t>(url[1]))) << 8) |
        static_cast<uint32_t>(AsciiLower(static_cast<uint8_t>(url[2])));
    for (size_t i = 3; i < url.size(); ++i) {
      key = (key << 8) | AsciiLower(static_cast<uint8_t>(url[i]));
      const uint32_t h = (key * 2654435761u) >> 16;
      const uint32_t word = ReadU32(data_, token_bits_off_ + (h >> 5) * 4u);
      if (!(word & (1u << (h & 31)))) {
        continue;
      }
      const uint32_t bucket = h >> token_shift_;
      const uint32_t begin = ReadU16(data_, token_offsets_off_ + bucket * 2u);
      const uint32_t end =
          ReadU16(data_, token_offsets_off_ + (bucket + 1u) * 2u);
      if (begin < token_base_rule_ || end > rules_count_) {
        continue;
      }
      for (uint32_t r = begin; r < end; ++r) {
        if (ReadU32(data_, token_keys_off_ + (r - token_base_rule_) * 4u) !=
            key) {
          continue;
        }
        const uint8_t flags = ReadU8(data_, rules_off_ + r * kRuleSize + 10u);
        const bool is_allow = (flags & kFlagAllow) != 0;
        if (blocked && !is_allow) {
          continue;
        }
        if (MatchesRule(r, url, after_host, /*is_host_rule=*/false, top_host,
                        type_bit, &third_party_cache, third_party_fn, ctx)) {
          if (is_allow) {
            return false;
          }
          blocked = true;
        }
      }
    }
  }

  return blocked;
}

}  // namespace network::xobrowser
