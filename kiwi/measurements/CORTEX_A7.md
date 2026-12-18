# XoBrowser 145 on four Cortex-A7 cores

## Test environment

Android 7.0 and 7.1.1 ran in the Android emulator with four online ARM
Cortex-A7 r0p5 cores, 2 GiB RAM, 480 × 854 pixels at 240 dpi, and
SwiftShader graphics. Each guest reported CPU part 0xc07 and cores 0–3.
The kernel listed Thumb division but omitted ARM division, so a small native
test executed both instructions and verified their results on each guest.
Emulation does not reproduce the phone's 200–1267 MHz clock, GPU or thermal
behavior. Run the [offline scroll check](../tests/phone_check.html) on the
phone for animation callback timings.

## Build 763216170

[The updated APK source](https://github.com/tyk-swe/src.next/tree/5f8bd2244c129347f2f9f837ea612341841bac02)
retains Chromium 145.0.7632.161 and the two ARM libraries from build
763216160. Android can draw the toolbar earlier when starting with an
empty profile. The handling of restored tabs and incognito tabs is unchanged.
The signing certificate matches earlier builds of this fork. The signed APK
is 179,326,373 bytes with SHA-256
`0a6408cd13dd08aecbc26391eeba4ba9daf70d6b5d6f4c7646b7d120d68eca31`.

All 17 browser checks passed on each of four emulator installations. These
covered a clean install and upgrades from Kiwi 763216120 and XoBrowser
763216160 on Android 7.0, plus an upgrade from 763216160 on Android 7.1.1.
Every upgrade preserved the Android UID, cookie, IndexedDB record and local
storage value. The two test extensions were active in Kiwi and inactive in
the upgraded browser. Both Android versions passed 129 class checks and
recovered the draft and session after memory pressure.

A comparison on two emulators, exchanging the builds between trials, showed
the toolbar sooner with the change. Full new-tab page timing varied. The
signed update had no black frames in 31 screenshots sampled from Continue
to the first new-tab page. A separate test opened a link as the 32nd tab and
verified the first request arrived only after selecting that tab.

### Scrolling in build 763216170

The [20 observations](763216170.csv) cover five matched rounds of the local
article feed per build. Each round started with the app stopped and followed
with one warm navigation. The callback is timed on the host. Frame intervals
and scroll durations are timed on Android. The table shows medians.

| Launch | Build | Callback (host s) | 64 steps (guest ms) | 95th percentile gap (guest ms) | PSS (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cold | 150 | 52.57 | 2,500 | 50.0 | 117.7 |
| Cold | 170 | 45.78 | 3,050 | 100.0 | 117.9 |
| Warm | 150 | 18.84 | 2,133 | 33.4 | 120.5 |
| Warm | 170 | 18.52 | 2,183 | 50.1 | 120.7 |

Build 170 reached the cold callback 12.9% sooner. Scrolling took 22.0%
longer on the cold page and 2.3% longer on the warm page. These emulator
results do not establish smoother scrolling on a physical phone. A separate
sequence of ten warm grid navigations kept the same process and used a
median 116.5 MiB total PSS.

In a supplemental multithreaded emulator run the page loaded but the
benchmark timed out. A diagnostic repeat reported zero scroll distance.
After the benchmark started waiting for a usable viewport, two cold and
two warm runs completed 256 steps. One run waited 26 extra frames. The
supplemental measurements are separate from the table above.

[Full check results and measurement summaries](763216170-checks.json)
include both OS versions and the offline page export check. An on-device
test is needed to measure the phone's GPU and CPU behavior.

## Build 763216160

[Build 763216160](https://github.com/tyk-swe/src.next/tree/ccb564f33e7d1c158f786137b66a88acb9474cd7)
uses Chromium 145.0.7632.161. The signed APK is 179,326,373 bytes. Its SHA-256
digest is `5a1f0f61019a804b1c4bab25dd416670d26666b46d1bb1887313798e6ccbd19f`.

### Installation and browser behavior

The APK installed with the same package and signing key as the two prior
builds. Each upgrade kept the Android app UID. The installed APK matched
the original SHA-256 digest on each device.

| Android | Starting profile | Browser checks | Site data after update |
| --- | --- | ---: | --- |
| 7.0 | Clean install | 17/17 | New profile |
| 7.0 | Kiwi 763216120 with two active extensions | 17/17 | 3/3 |
| 7.0 | XoBrowser 763216150 | 17/17 | 3/3 |
| 7.1.1 | XoBrowser 763216150 | 17/17 | 3/3 |

Before the Kiwi upgrade the test page detected both Manifest V2 and V3
content scripts. After upgrading neither ran. Each upgrade preserved a
cookie, a local storage value and an IndexedDB record. Browser checks also
covered navigation, history, JavaScript, layout, canvas, H.264, AAC, Web
Workers, WebAssembly and the contents of a downloaded file.

### Stability and memory

* In the Android 7.0 reading-list test, the background page made no HTTP
  request while the original tab was active or the tab switcher was open.
  Selecting the new tab loaded the article.
* Both Android versions recovered the draft and session after a background
  `TRIM_MEMORY_COMPLETE` signal. The browser process stayed alive.
* A clean profile completed ten warm local navigations after a cold launch
  without a browser restart. Median proportional memory across the browser
  and its children was 116.2 MiB during the warm loads. The largest of the
  ten samples was 118.0 MiB. Real pages can use more.
* A separate multithreaded emulator timed out during GPU startup on build
  763216150. The system launcher was also unresponsive before that test.
  With 763216160 installed on that guest, three cold starts, three warm
  navigations and 384 scroll steps completed without another GPU timeout.
  Both sides used the same experimental 1280-pixel painting distance.
  The distributed build retains Chromium's 3000-pixel default.
* The first setup transition showed a black screen on the emulator
  before the new-tab page appeared. The browser remained alive.

The [recorded checks](763216160-checks.json) include the ABI, code generation
samples, results by profile, archived package sizes and memory observations.

### Comparison with build 763216150

The [80 observations](763216160.csv) compare 763216150 with 763216160 on
Android 7.0. Each pair started from copies of the same saved data. Two batches
of five pairs used opposite host CPU assignments. Each round stopped the browser
for the first navigation and reused its process for the second. Both guests
reported four Cortex-A7 cores. QEMU used instruction-counted time. The emulator
and host clocks advance at different rates, so compare the two builds **within
a column**. These timings cannot predict speed on a phone.

Each row contains the median of ten observations. The first two timings use
the host clock, beginning with the Android launch command. The callback
follows layout and two animation frames. First visible content was sampled
by looking for a different grid color on each navigation, once every two
seconds. Both differences in visible content are smaller than that interval.

| Grid | Build | Callback (host s) | First visible (host s) | PSS (MiB) |
| --- | ---: | ---: | ---: | ---: |
| Cold | 150 | 51.04 | 54.86 | 114.9 |
| Cold | 160 | 46.55 | 55.56 | 115.1 |
| Warm | 150 | 18.84 | 19.93 | 118.1 |
| Warm | 160 | 18.34 | 19.54 | 118.4 |

On the article feed, the script moved four viewport heights down and back
in 64 steps, starting immediately after the initial frames. The last two
columns are measured on the Android clock. The 95th percentile column shows
the median of the ten per-navigation 95th percentiles.

| Feed | Build | Callback (host s) | Scroll duration (guest ms) | 95th percentile gap (guest ms) |
| --- | ---: | ---: | ---: | ---: |
| Cold | 150 | 49.46 | 1,922 | 50.0 |
| Cold | 160 | 44.66 | 2,381 | 83.3 |
| Warm | 150 | 17.90 | 1,622 | 33.3 |
| Warm | 160 | 17.84 | 1,647 | 44.5 |

The cold callback was earlier in build 160. Cold scrolling took 23.9%
longer, and some frames had longer gaps. Across the four cases, median PSS
differed by at most 0.4%. A real-device check is needed to judge smoothness.
The CSV counts intervals greater than 33.4 ms after rounding to a tenth of a
millisecond. Its empty columns apply only to the other workload.
