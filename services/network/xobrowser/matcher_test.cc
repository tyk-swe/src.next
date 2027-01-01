// Copyright 2026 The XoBrowser Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

#include "services/network/xobrowser/matcher.h"

#include <algorithm>
#include <array>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <initializer_list>
#include <string>
#include <vector>

using network::xobrowser::FilterMatcher;
using network::xobrowser::RequestType;

namespace {

bool IsThirdParty(void* ctx) {
  return *static_cast<bool*>(ctx);
}

bool CountThirdParty(void* ctx) {
  ++*static_cast<int*>(ctx);
  return true;
}

std::vector<uint8_t> ReadFile(const char* path) {
  std::ifstream in(path, std::ios::binary | std::ios::ate);
  if (!in) {
    std::fprintf(stderr, "Failed to open %s\n", path);
    std::exit(2);
  }
  const auto size = in.tellg();
  std::vector<uint8_t> buf(static_cast<size_t>(size));
  in.seekg(0);
  in.read(reinterpret_cast<char*>(buf.data()), size);
  return buf;
}

void Check(bool cond, const char* msg) {
  if (!cond) {
    std::fprintf(stderr, "FAIL: %s\n", msg);
    std::exit(1);
  }
}

bool Test(const FilterMatcher& m,
          std::string_view url,
          std::string_view host,
          size_t after_host,
          std::string_view top_host,
          RequestType type,
          bool third_party) {
  Check(after_host >= host.size() && after_host <= url.size() &&
            url.substr(after_host - host.size(), host.size()) == host,
        "valid test host offset");
  return m.ShouldBlock(url, host, after_host, top_host, type, &IsThirdParty,
                       &third_party);
}

// The benchmark uses only static HTTP(S) URLs without credentials or IPv6.
// Resolve host offsets before timing, just as GURL does for the browser.
struct Sample {
  Sample(std::string_view spec, RequestType kind = RequestType::kScript)
      : url(spec), type(kind) {
    const size_t begin = url.find("://") + 3;
    after_host = url.find_first_of("/:", begin);
    host = url.substr(begin, after_host - begin);
  }

  std::string_view url;
  RequestType type;
  std::string_view host;
  size_t after_host;
};

void Benchmark(const FilterMatcher& m,
               const char* name,
               std::initializer_list<Sample> requests) {
  constexpr int kRounds = 1024;
  std::array<double, 9> times{};
  int blocked = 0;
  int calls = 0;
  for (double& sample : times) {
    blocked = calls = 0;
    const auto start = std::clock();
    for (int i = 0; i < kRounds; ++i) {
      for (const auto& r : requests) {
        blocked += m.ShouldBlock(r.url, r.host, r.after_host, "news.site",
                                 r.type, &CountThirdParty, &calls);
      }
    }
    sample = 1e9 * (std::clock() - start) /
             (static_cast<double>(CLOCKS_PER_SEC) * kRounds * requests.size());
  }
  std::sort(times.begin(), times.end());
  std::printf("%s: %.1f median CPU ns/request, %d/%zu blocked, "
              "%d third-party checks per pass\n",
              name, times[times.size() / 2], blocked / kRounds, requests.size(),
              calls / kRounds);
}

void RunBenchmarks(const FilterMatcher& m) {
  using T = RequestType;
  Benchmark(m, "Ordinary assets", {
      {"https://cdn.static.example.net/app.5f6488.css", T::kStylesheet},
      {"https://cdn.jsdelivr.net/npm/@undecaf/"
       "barcode-detector-polyfill/dist/index.min.js"},
      {"https://www.google.com/generate_204?atyp=csi&bl=adv&x=1",
       T::kXmlHttpRequest},
      {"https://localhost:12345/bundle.min.js"},
      {"https://www.youtube.com/youtubei/v1/player?key=1223",
       T::kXmlHttpRequest},
      {"https://example.com/images/logo.png", T::kImage},
      {"https://assets.example.com/foobar/script.min.js"},
      {"https://cdn.example.org/lib/jquery.min.js"},
      {"https://fonts.gstatic.com/path/test.woff2", T::kFont},
      {"https://cdn.shopify.com/s/files/1/0530/collections/"
       "tank.jpg?v=1701282667&width=320", T::kImage},
      {"https://storage.googleapis.com/static-content-bucket/index-latest.html",
       T::kSubdocument},
      {"https://images.example.com/_next/static/chunks/app/"
       "pages.tsx-7e3b89a216ecd43b.js"},
      {"https://www.facebook.com/help/101203921653912/assets/script.js"},
      {"https://upload.wikimedia.org/wikipedia/commons/thumb/1/1d/"
       "Illustration_of_some_city.jpg/320px-Illustration_of_some_city.jpg",
       T::kImage},
      {"https://maps.google.com/maps/api/js?libraries=places&callback=initialize"},
      {"http://127.0.0.1:41697/xobrowser-check/app.js"},
      {"https://www.gstatic.com/recaptcha/releases/1672/api.js"},
      {"https://www.wikipedia.org/portal/wikipedia.org/assets/"
       "img/Wikipedia-logo-v2.png", T::kImage},
      {"https://www.example.com/fetch?param=TestValue&title=Example"
       "&data=abcdef123456", T::kXmlHttpRequest},
      {"https://example.com:8443/asset.js"},
  });
  Benchmark(m, "Tracker assets", {
      {"https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js"},
      {"https://securepubads.g.doubleclick.net/tag/js/gpt.js"},
      {"https://www.google-analytics.com/analytics.js"},
      {"https://ads.example.com/banner/abf.js"},
      {"https://www.googletagmanager.com/gtm.js?id=EXAMPLE"},
      {"https://analytics.twitter.com/i/adsct?d=", T::kPing},
      {"https://static.example.net/css/fingerprint.js?ab"},
      {"https://cdn.site/min/track/go.php?foo=abc&referer_url=",
       T::kXmlHttpRequest},
  });
}

}  // namespace

int main(int argc, char** argv) {
  if (argc != 3) {
    std::fprintf(stderr,
                 "usage: %s <custom.bin|--benchmark> "
                 "<easylist_combo.bin|--fixture-only>\n",
                 argv[0]);
    return 2;
  }
  if (std::string_view(argv[1]) == "--benchmark") {
    auto bytes = ReadFile(argv[2]);
    FilterMatcher matcher(bytes.data(), bytes.size());
    Check(matcher.is_valid(), "benchmark table valid");
    RunBenchmarks(matcher);
    return 0;
  }

  // 1. Custom rule semantics test.
  {
    auto bytes = ReadFile(argv[1]);
    FilterMatcher m(bytes.data(), bytes.size());
    Check(m.is_valid(), "custom table valid");
    Check(!FilterMatcher(bytes.data(), bytes.size() - 1).is_valid(),
          "truncated table rejected");
    auto bad = bytes;
    const uint32_t too_many_hosts = 0x40000001u;
    std::memcpy(bad.data() + 28, &too_many_hosts, sizeof(too_many_hosts));
    Check(!FilterMatcher(bad.data(), bad.size()).is_valid(),
          "overflowing host entry count rejected");

    // Host block + exception override
    Check(Test(m, "https://ads.example.com/a.js", "ads.example.com", 23,
               "news.site", RequestType::kScript, true),
          "block host");
    Check(Test(m, "https://sub.ads.example.com/a.js", "sub.ads.example.com", 27,
               "news.site", RequestType::kScript, true),
          "block subdomain of host");
    Check(!Test(m, "https://ads.example.com/safe.js", "ads.example.com", 23,
                "news.site", RequestType::kScript, true),
          "allow exception overrides host block");
    Check(!Test(m, "https://ads.example.com-evil.test/a.js",
                "ads.example.com-evil.test", 33, "news.site",
                RequestType::kScript, true),
          "no partial host match");
    Check(Test(m, "https://ads.example.com./a.js", "ads.example.com.", 24,
               "news.site", RequestType::kScript, true),
          "fully qualified hostname matches without the root dot");
    Check(!Test(m, "https://ads.example.com./safe.js", "ads.example.com.", 24,
                "news.site", RequestType::kScript, true),
          "root dot does not shift a path exception");
    Check(!Test(m, "https://safe.blocked.test/a.js", "safe.blocked.test", 25,
                "news.site", RequestType::kScript, true),
          "subdomain allow overrides parent block");

    // Third-party & first-party
    Check(Test(m, "https://trk.example.org/p.png", "trk.example.org", 23,
               "news.site", RequestType::kImage, true),
          "third-party blocks 3p");
    Check(!Test(m, "https://trk.example.org/p.png", "trk.example.org", 23,
                "example.org", RequestType::kImage, false),
          "third-party allows 1p");
    int calls = 0;
    Check(!m.ShouldBlock("https://metrics.test/main.js", "metrics.test", 20,
                         "news.site", RequestType::kScript, &CountThirdParty,
                         &calls) && calls == 0,
          "unmatched paths avoid a domain registry lookup");
    Check(!m.ShouldBlock("https://metrics.test/collect-safe", "metrics.test", 20,
                         "news.site", RequestType::kScript, &CountThirdParty,
                         &calls) && calls == 1,
          "matching block and exception share one registry lookup");

    // Type mask
    Check(Test(m, "https://onlyjs.example.net/x", "onlyjs.example.net", 26,
               "news.site", RequestType::kScript, true),
          "type mask blocks script");
    Check(!Test(m, "https://onlyjs.example.net/x", "onlyjs.example.net", 26,
                "news.site", RequestType::kImage, true),
          "type mask allows image");

    // Domain option (positive and negative)
    Check(Test(m, "https://dom.example.io/b.js", "dom.example.io", 22,
               "sub.allow.com", RequestType::kScript, true),
          "domain positive matches subdomain");
    Check(!Test(m, "https://dom.example.io/b.js", "dom.example.io", 22,
                "skip.allow.com", RequestType::kScript, true),
          "domain negative excludes subdomain");
    Check(!Test(m, "https://dom.example.io/b.js", "dom.example.io", 22,
                "notallow.com", RequestType::kScript, true),
          "domain does not match suffix collision");
    Check(Test(m, "https://dom.example.io/b.js", "dom.example.io", 22,
               "sub.allow.com.", RequestType::kScript, true),
          "domain matches a fully qualified top host");
    auto matches_list = [&](std::string_view path, std::string_view top_host) {
      return Test(m, "https://lists.test/" + std::string(path), "lists.test",
                  18, top_host, RequestType::kScript, true);
    };
    Check(matches_list("positive", "sub.d15.test"),
          "last entry in a long list matches a subdomain");
    Check(!matches_list("mixed", "skip.d0.test"),
          "late exclusion wins over an earlier positive");
    Check(matches_list("mixed", "sub.d0.test"),
          "mixed list accepts a non-excluded subdomain");
    Check(!matches_list("negative", "d1.test"),
          "negative-only list excludes matching hosts");
    Check(matches_list("POSITIVE?" + std::string(600, 'q'), "d1.test"),
          "host path tag ignores case on the long URL path");
    for (int i = 0; i < 256; ++i) {
      const auto host = "other" + std::to_string(i) + ".test";
      Check(!matches_list("positive", host) && !matches_list("mixed", host) &&
                matches_list("negative", host),
            "domain prefilter cannot change a nonmember decision");
    }
    Check(Test(m, "https://port.test:8181/collect", "port.test", 17,
               "news.site", RequestType::kScript, true),
          "explicit port patterns skip the path tag");
    Check(Test(m, "https://star.test//ad", "star.test", 17, "news.site",
               RequestType::kScript, true),
          "separator wildcard skips the path tag");

    // Separator & right anchor
    Check(Test(m, "https://sep.test/ad", "sep.test", 16, "news.site",
               RequestType::kScript, true),
          "caret matches end of url");
    Check(Test(m, "https://sep.test/ad?x=1", "sep.test", 16, "news.site",
               RequestType::kScript, true),
          "caret matches query separator");
    Check(!Test(m, "https://sep.test/adx", "sep.test", 16, "news.site",
                RequestType::kScript, true),
          "caret rejects word char");

    // Wildcard + case insensitivity + generic token rule + exception
    Check(Test(m, "https://cdn.site/PROMO/banner_123.JS", "cdn.site", 16,
               "news.site", RequestType::kScript, true),
          "generic wildcard token rule matches case-insensitively");
    Check(!Test(m, "https://cdn.site/promo/banner_ok.js", "cdn.site", 16,
                "news.site", RequestType::kScript, true),
          "generic allow overrides block");
    Check(Test(m, "https://exact.test/end", "exact.test", 18, "news.site",
               RequestType::kImage, true),
          "right anchor matches exact end");
    Check(!Test(m, "https://exact.test/end/more", "exact.test", 18, "news.site",
                RequestType::kImage, true),
          "right anchor rejects trailing chars");
    Check(Test(m, "https://exact.test/a/b/c/end", "exact.test", 18, "news.site",
               RequestType::kImage, true),
          "wildcard + right anchor retry matches end");
    Check(!Test(m, "https://127.0.0.1:8080/index.html", "127.0.0.1", 17,
                "127.0.0.1", RequestType::kScript, false),
          "normal localhost request allowed");

    // Parent host unconditional block overridden by generic allow exception
    Check(!Test(m, "https://blocked.test/allowed_token/x.js", "blocked.test",
                20, "news.site", RequestType::kScript, true),
          "generic allow overrides unconditional host block");

    // Domain-anchored generic rule
    Check(Test(m, "https://sub.adgw-12.example/x.js", "sub.adgw-12.example", 27,
               "news.site", RequestType::kScript, true),
          "domain-anchored generic rule matches host label");
    Check(!Test(m, "https://ok.example/adgw-12/x.js", "ok.example", 18,
                "news.site", RequestType::kScript, true),
          "domain-anchored generic rule skips path");
    Check(!Test(m, "https://adgw-12.example@cdn.site/x.js", "cdn.site", 32,
                "news.site", RequestType::kScript, true),
          "domain-anchored generic rule skips credentials");
    Check(Test(m, "https://start.test/path/more", "start.test", 18,
               "news.site", RequestType::kScript, true),
          "left anchor matches the URL start");
    Check(!Test(m, "https://cdn.site/https://start.test/path", "cdn.site", 16,
                "news.site", RequestType::kScript, true),
          "left anchor ignores embedded URLs");

    // A literal can only be rejected at one token position at a time. A
    // wildcard rule, by contrast, must not rescan the URL on each token hit.
    Check(Test(m, "https://cdn.site/once-only.js/once-only.js", "cdn.site", 16,
               "news.site", RequestType::kScript, true),
          "later literal token can satisfy the right anchor");
    Check(!Test(m, "https://cdn.site/once-only.js?t=1", "cdn.site", 16,
                "news.site", RequestType::kScript, true),
          "right-anchored literal rejects a query");
    Check(Test(m, "https://cdn.site/tracker-pixel-1.png", "cdn.site", 16,
               "news.site", RequestType::kImage, true),
          "trailing star still matches any suffix");
    Check(Test(m, "https://cdn.site/client_12.js?report&test=report", "cdn.site",
               16, "news.site", RequestType::kScript, true),
          "multiple stars and right anchor retry");
    std::string repeated = "https://cdn.site/";
    for (int i = 0; i < 1024; ++i) {
      repeated += "/Stats.php?";
    }
    Check(!Test(m, repeated, "cdn.site", 16, "news.site", RequestType::kScript,
                true),
          "many wildcard prefixes without the suffix");
    Check(Test(m, repeated + "HTTP", "cdn.site", 16, "news.site",
               RequestType::kScript, true),
          "wildcard sees the last suffix on a long request");

    // Long URL (> 512 bytes) exercises non-stack-buffer fallback path.
    {
      const std::string pad(600, 'q');
      const std::string long_block =
          "https://cdn.site/" + pad + "/PROMO/banner_123.JS";
      const std::string long_allow =
          "https://cdn.site/" + pad + "/PROMO/banner_ok.JS";
      const std::string long_host_allow =
          "https://blocked.test/" + pad + "/ALLOWED_TOKEN/x.js";
      Check(Test(m, long_block, "cdn.site", 16, "news.site",
                 RequestType::kScript, true),
            "long mixed-case URL blocked by generic rule");
      Check(!Test(m, long_allow, "cdn.site", 16, "news.site",
                  RequestType::kScript, true),
            "long mixed-case URL allowed by exception rule");
      Check(!Test(m, long_host_allow, "blocked.test", 20, "news.site",
                  RequestType::kScript, true),
            "long mixed-case URL host block overridden by allow token");
    }

    std::printf("Custom semantics tests: PASSED\n");
  }
  if (std::string_view(argv[2]) == "--fixture-only") {
    return 0;
  }

  // 2. Full EasyList + EasyPrivacy smoke & timing benchmark.
  {
    auto bytes = ReadFile(argv[2]);
    FilterMatcher m(bytes.data(), bytes.size());
    Check(m.is_valid(), "easylist+easyprivacy table valid");

    Check(Test(m, "https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js",
               "pagead2.googlesyndication.com", 37, "example.com",
               RequestType::kScript, true),
          "EasyList blocks googlesyndication");
    Check(Test(m, "https://securepubads.g.doubleclick.net/tag/js/gpt.js",
               "securepubads.g.doubleclick.net", 38, "example.com",
               RequestType::kScript, true),
          "EasyList blocks doubleclick");
    Check(Test(m, "https://www.google-analytics.com/analytics.js",
               "www.google-analytics.com", 32, "example.com",
               RequestType::kScript, true),
          "EasyPrivacy blocks google-analytics");
    Check(!Test(m, "https://example.com/assets/app.js", "example.com", 19,
                "example.com", RequestType::kScript, false),
          "normal site asset allowed");
    Check(!Test(m, "http://127.0.0.1:41697/xobrowser-check/app.js?trial=1",
                "127.0.0.1", 16, "127.0.0.1", RequestType::kScript, false),
          "local check page allowed");
    Check(Test(m, "http://127.0.0.1:41697/xobrowser-check/fingerprint.js?trial=1",
               "127.0.0.1", 16, "127.0.0.1", RequestType::kScript, false),
          "same-origin loopback fingerprint script blocked");
    Check(!Test(m, "https://github.com/fingerprint.js", "github.com", 18,
                "github.com", RequestType::kScript, false),
          "EasyPrivacy domain exclusion honored");

    // Microbenchmark: 100k ordinary requests.
    constexpr int kIters = 100000;
    volatile bool sink = false;
    const auto t0 = std::chrono::steady_clock::now();
    for (int i = 0; i < kIters; ++i) {
      sink = Test(m,
                  "https://static.wikipedia.org/assets/v123/style-sheet-bundle.min.css",
                  "static.wikipedia.org", 28, "en.wikipedia.org",
                  RequestType::kStylesheet, true);
    }
    const auto t1 = std::chrono::steady_clock::now();
    const double ns =
        std::chrono::duration<double, std::nano>(t1 - t0).count() / kIters;
    std::printf("EasyList+EasyPrivacy smoke tests: PASSED (%zu bytes, %.1f ns/ordinary request, sink=%d)\n",
                bytes.size(), ns, sink ? 1 : 0);
  }
  return 0;
}
