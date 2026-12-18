# XoBrowser 145 on four Cortex-A7 cores

[Build 763216160](https://github.com/tyk-swe/src.next/tree/ccb564f33e7d1c158f786137b66a88acb9474cd7)
uses Chromium 145.0.7632.161. The signed APK is 179,326,373 bytes. Its SHA-256
digest is `5a1f0f61019a804b1c4bab25dd416670d26666b46d1bb1887313798e6ccbd19f`.

## Test environment

Android 7.0 and 7.1.1 ran in the Android emulator with four online ARM
Cortex-A7 r0p5 cores, 2 GiB RAM, 480 × 854 pixels at 240 dpi, and
SwiftShader graphics. Each guest reported CPU part 0xc07 and cores 0–3.
The kernel listed Thumb division but omitted ARM division, so a small native
test executed both instructions and verified their results on each guest.
Emulation does not reproduce the phone's 200–1267 MHz clock, GPU or thermal
behavior. Run the [offline scroll check](../tests/phone_check.html) on the
phone for animation callback timings.

## Installation and browser behavior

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

## Stability and memory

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
