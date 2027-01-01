# XoBrowser for Android 7

<img src="kiwi/brand/xobrowser.svg" width="80" height="80" alt="XoBrowser">

XoBrowser is a standalone Chromium **145.0.7632.161** build for
**32-bit ARMv7-A phones running Android 7.0 or 7.1** (API 24–25).
It is tuned for four Cortex-A7 cores, 2 GiB RAM and a 480p screen.
The manifest target SDK is 26. The optimizer assumes API 24–25 throughout
the Java and native code, so use it only on those Android releases.
The renderer requires NEON, VFPv4 and hardware integer division. An older
ARMv7 chip can accept the APK and still fail to execute it. The browser
requires OpenGL ES 2.0 and prefers ES 3 when available.

## Installing XoBrowser

Build `763216250` uses the application ID `com.xobrowser.browser` and the
launcher `com.xobrowser.browser.Main`. Install it as a separate app. Earlier
Kiwi and XoBrowser installs keep their own profiles. There is no automatic
import of tabs, sign-ins, site data or preferences.

The browser uses its built-in new tab, bookmarks and history pages. Browser
extensions are disabled at build time.

There is no automatic update channel. Google account sync is unavailable.

### Updating a profile on Android 7.1

If you cleared an older build's app storage and then used the browser again,
back up important data before installing an update. On the Android 7.1.1
test image, clearing storage left the old code cache directory number in
place. The new profile reused that number. Android's
[package installer](https://android.googlesource.com/platform/frameworks/base/+/android-7.1.1_r1/services/core/java/com/android/server/pm/PackageManagerService.java#14456)
clears the code cache during replacement and
[locates it by directory number](https://android.googlesource.com/platform/frameworks/native/+/android-7.1.1_r1/cmds/installd/utils.cpp#839).
In that case it cleared the browser profile.

Build `763216250` checks both cache directory records at startup on
Android 7.1. It corrects stale entries for the app's own cache directories
when the device permits it. This can protect later updates after the fixed
build has run. It cannot restore data cleared by the installer before launch.

## Browser controls

* **Night mode** switches the browser theme and website darkening together.
  Turning it off restores the previous theme. **Desktop site** and **Open
  Developer Tools** are available from the same menu.
* **Block ads & trackers** uses built-in EasyList and EasyPrivacy network
  rules. Toggle it on the current site to make an exception. The filter
  cannot remove every ad.
* Setup runs signed out. The regular new-tab page has direct shortcuts
  to Bookmarks, History and Downloads. XoBrowser skips the Discover feed
  when its card renderer is unavailable.

## Build

Use Linux x86-64 with Git, Python 3, and the
[Chromium Android build prerequisites](https://chromium.googlesource.com/chromium/src/+/1ba6b4b4e4cb978378390eaf8129d1c4e7a69cf8/docs/android_build_instructions.md).
Allow at least 100 GB of free space. ThinLTO also keeps an incremental link cache.
The ARMv7 build runs 32-bit V8 generators on
the host. On Ubuntu, make sure `gperf`, `libc6-i386`, `lib32gcc-s1`,
`pkg-config`, and `libexpat1:i386` are installed.

Run from this repository. Choose a dedicated build directory outside it.

```sh
python3 kiwi/build.py ../kiwi-build -j 16
```

The APK is written to
`../kiwi-build/src/out/XoBrowser/apks/ChromePublic.apk`. The profile turns off
Android debugging. Chromium still signs local builds with its public debug
key by default. Use that key only for disposable test installs.

The profile uses size-optimized ARM code, Chromium's Android sample profile,
the ARM startup order file and an optimized ThinLTO link for the browser
library. The build checks the sample profile before using it.
On a checkout that predates this change, run once online to fetch the
sample profile before using `--offline`. Use `--out Tune` to build in
`src/out/Tune` alongside an existing build in `src/out/XoBrowser`.

On ARMv7 devices with up to 2 GiB of RAM, XoBrowser also opts into Chromium's
partial low-end mode. It uses smaller caches for inactive web storage and
thread allocations, and avoids duplicate buffers during partial image decodes.
The mode also adjusts media buffering. It leaves site isolation intact.

The production profile compiles native targets globally for Cortex-A7
(`-mcpu=cortex-a7 -mfpu=neon-vfpv4`), preserving Thumb-2 and Android's softfp
calling convention, and enables hardware `sdiv`/`udiv` in V8 embedded builtins.
It packs dynamic relocations with Android's APS2 format (`ANDROID_REL`), uses
relative C++ vtables, enables ModernLinker RELRO sharing across child processes
via Nougat's ashmem shim, bundles the standard `snapshot_blob_32.bin`,
zero-initializes stack variables, disables Java runtime asserts and BackupRefPtr, and
strips unwind tables, pseudolocales, Dawn/WebGPU, ANGLE/SwiftShader Vulkan,
Glic and unused developer tracing features. Mobile Safe Browsing support
depends on the device having a compatible external service. It uses an `XBF2`
EasyList/EasyPrivacy matcher compiled at `-O3` with an allow-token early-exit
bitset and aligned typed table pointers. The browser leaves CPU frequency and
scheduling to Android.

On this phone, XoBrowser uses a short fade for the tab switcher and a
simpler menu. When there is no tab to restore, XoBrowser lets the
toolbar appear as the new-tab page loads. This avoids a black transition
after setup. Existing tabs and incognito restoration keep their usual draw
conditions. The hardware checks still work when Android takes cores offline.
Opening an HTTP or HTTPS link in a background tab queues it until you select it.
This leaves more resources for the visible page. The queued page needs a
connection when you first switch to it. Links opened in the foreground
still load immediately.

The repository contains a selection of upstream files. The script fetches the
full source and dependencies, checks revisions, applies only the files named
in [kiwi/overlay.list](kiwi/overlay.list), and builds with the
[Android profile](.build/production_build_reference/args.gn). Re-running it
preserves completed work. It refuses to overwrite local edits to managed files.

```sh
# Reuse a fully fetched build directory after making changes.
python3 kiwi/build.py ../kiwi-build --offline -j 16

# Run the host tests and the Java API probe on an API 24 ARMv7 test device.
python3 -m unittest discover -s kiwi/tests
python3 kiwi/tests/run_api_probe.py ../kiwi-build --serial emulator-5554 --api 24
python3 kiwi/tests/run_egl_probe.py ../kiwi-build --serial emulator-5554
python3 kiwi/tests/run_shared_memory_probe.py ../kiwi-build --serial emulator-5554
python3 kiwi/tests/run_media_probe.py ../kiwi-build --serial emulator-5554
python3 kiwi/tests/run_class_probe.py ../kiwi-build --serial emulator-5554
python3 kiwi/tests/run_image_probe.py ../kiwi-build --serial emulator-5554
python3 kiwi/tests/run_webapk_probe.py ../kiwi-build --serial emulator-5554 \
  --apk ../kiwi-build/src/out/XoBrowser/apks/ChromePublic.apk
```

## What the checks cover

The [build 763216220 component results](kiwi/measurements/763216220-components.md)
cover touch events, toolbar redraws, filtering, previews, download sharing and
480p video decoding on Android 7.

The build checks 20 ThinLTO objects for the Cortex-A7 target, Thumb-2,
NEON, VFPv4 and integer division in both ARM and Thumb mode. Samples cover
touch input, tab previews, video, network filtering, compositing, painting,
bitmap decoding, scheduling, page loading and text shaping.

The build runs `kiwi/verify_apk.py` after signing. It checks the package and
version, launcher, SDK and OpenGL ES requirements, signature, ZIP alignment,
V8 snapshot, ICU data, resource packs, DEX headers, Java backport, and 32-bit
ARM shared objects. It validates the indexes of all 81 base locale packs and
compares their translation IDs, including aliases, with the US English pack.
It checks native dependencies against the Android 7 system libraries.
It checks that activity themes resolve in the packaged resources and that
providers and permissions use the standalone package name.
Run it separately with the command below.

```sh
python3 kiwi/verify_apk.py ../kiwi-build
```

## Signing for installation

Use a private [Android signing key](https://developer.android.com/studio/publish/app-signing)
outside the source tree. Set `KEYSTORE` to its path and `KEY_ALIAS` to the
alias. The signing tool prompts for the password.

```sh
src="$(realpath ../kiwi-build/src)"
export JAVA_HOME="$src/third_party/jdk/current"
"$src/third_party/android_sdk/public/build-tools/36.0.0/apksigner" sign \
  --ks "$KEYSTORE" --ks-key-alias "$KEY_ALIAS" --min-sdk-version 24 \
  --v2-signing-enabled true --v3-signing-enabled true --v4-signing-enabled false \
  --out ../XoBrowser-armv7.apk "$src/out/XoBrowser/apks/ChromePublic.apk"
python3 kiwi/verify_apk.py ../kiwi-build --apk ../XoBrowser-armv7.apk
adb install ../XoBrowser-armv7.apk
```

Keep a protected backup of the key. Android 7 requires the same signer for
updates. If you installed a debug-signed test build, back up any data you want
to keep before uninstalling it to switch signers.

### Disposable test devices

For a test device that needs the **public AOSP testkey**, set `TESTKEY_DIR`
to the directory with the Android platform build's `testkey.pk8` and
`testkey.x509.pem`. Anyone can sign an update with this key. Keep personal
accounts and private browsing data off these test installs.

```sh
src="$(realpath ../kiwi-build/src)"
export JAVA_HOME="$src/third_party/jdk/current"
"$src/third_party/android_sdk/public/build-tools/36.0.0/apksigner" sign \
  --key "$TESTKEY_DIR/testkey.pk8" --cert "$TESTKEY_DIR/testkey.x509.pem" \
  --min-sdk-version 24 --v2-signing-enabled true --v3-signing-enabled true \
  --v4-signing-enabled false --out ../XoBrowser-test.apk \
  "$src/out/XoBrowser/apks/ChromePublic.apk"
python3 kiwi/verify_apk.py ../kiwi-build --apk ../XoBrowser-test.apk --testkey
```

The last command checks the v2 signature and certificate separately for
Android 7.0 and 7.1. The testkey is distinct from Chromium's default debug key.

## Device probes

The API probe runs the same R8 and L8 steps on a small Java program and executes
it with Android's runtime. It tests date arithmetic, collections, file I/O,
and the file descriptor lookup used by the system picker. Pass
`--api 25` for Android 7.1. The EGL probe draws a pixel using an ARMv7
binary and checks the color it reads back on the device. The shared-memory
probe checks that a second descriptor can read a buffer and cannot map it
for writing once the browser has marked it read-only. The class probe
selects the manifest components and key UI classes from the R8 mapping and
loads them in a 32-bit ART process without initializing the native engine.
The image probe uses the share sheet's decoder on Android 7. It compares
the original bitmap with a scaled preview and checks that invalid and missing
streams yield an empty preview. It creates its own image in memory.

The WebAPK probe uses the separate service DEX from your own XoBrowser build.
It installs a temporary test app that posts one local notification, checks
that it appears, cancels it, and then uninstalls the test app. Android 7
uses direct notifications. Android 8 and newer also support channels.
The APK verifier checks that the runtime version matches the packaged DEX
so cached WebAPKs can pick up the update.

On a test emulator where you have access to process memory maps, save a copy
of `/proc/<pid>/maps` for the running browser and each loaded child process.
Use captures from the same session. The following check compares the shared
read-only mappings without printing their addresses.

```sh
python3 kiwi/tests/check_relro.py browser.maps renderer.maps gpu.maps
```

Browser startup and navigation require separate tests of the complete APK.

## Source and attribution

The standalone build generates `chrome://credits` with third-party notices,
including the Kiwi UI attribution and Android Java backport.

* The [Chromium release](https://chromium.googlesource.com/chromium/src/+/1ba6b4b4e4cb978378390eaf8129d1c4e7a69cf8/)
  supplies the browser engine.
* [Kiwi Browser](https://github.com/kiwibrowser/src.next/tree/7be7edd1)
  provides the basis for the Android user interface. See
  [LICENSE.kiwi](LICENSE.kiwi) and [Chromium’s license](LICENSE).
* [XoBrowser artwork](kiwi/brand) includes editable SVG sources. Regenerate
  the packaged PNGs with `kiwi/brand/render.sh` using librsvg and DejaVu Sans.
* The [Android Java backport](third_party/kiwi_desugar/README.chromium)
  supplies time and file APIs absent from Nougat. Its configuration and
  runtime are pinned together.

The API 24 profile uses OpenSL ES and omits the Android 10 NDK hardware video
encoder. XoBrowser enables the [FFmpeg](third_party/ffmpeg/LICENSE.md) Chrome
codec configuration. On Android 7, the bundled software H.264 decoder avoids
the hardware-buffer video path that requires API 26. The media probe links
against the same FFmpeg and Opus archives to check decoded video and audio
directly on the device. With `--480p` and host FFmpeg with libx264, the probe
also decodes 24 moving 854×480 frames and compares all three image planes
against the host decode. Features that need newer system APIs, such as notification channels
and system autofill, are gated by OS version.

## Downloads on Android 7

With Android's Storage permission, XoBrowser can use the shared **Download**
folder. Without it, the default is
`Android/data/com.xobrowser.browser/files/Download` on the
primary storage volume. Open the browser's **Downloads** menu to access these
files. Move any files you want to keep out of the app-specific folder before
uninstalling XoBrowser.

## Browser smoke test

After installing the complete APK and finishing first-run setup, connect
a test device with ADB. The command below serves a temporary test page on
loopback and opens it specifically in this fork. It checks Chromium 145,
JavaScript, CSS layout, Canvas pixel readback, and a local fetch. The server
stops and removes its ADB reverse mapping after the run.

```sh
python3 kiwi/tests/run_browser.py ../kiwi-build --serial emulator-5554 --screenshot /tmp/xobrowser.png
```

Use `--report /tmp/xobrowser.json` to record the results along with the installed
version, ABI, Android release, and API level read by ADB. The web user agent
may report a different OS version.

For software-emulated ARM devices, `--timeout 1800 --check-timeout 240`
allows up to 30 minutes for the page report and four minutes for each
asynchronous history or video check. By default the page uses
30 and 60 seconds respectively. The pass criteria stay the same.

Pass `--navigation` to navigate between two pages, read the values written
to session and local storage on the first page, and exercise the browser
history using a same-document back navigation.

Pass `--platform` to test a cookie round trip, IndexedDB across two
transactions, a Web Worker message, and an addition function compiled
from WebAssembly. The page removes its test cookie and database.

Pass `--blocker on` to check that an ordinary script loads and a test URL
matching a bundled tracker rule is blocked both directly and after a redirect.
The local server also checks which requests reached it. To check a per-site
exception, allow ads for 127.0.0.1 and rerun with `--blocker off`. Restore the
site default after testing. Both scripts are harmless local fixtures.

Pass `--download` to check a real download. Tap **Download a test file** on
the page and confirm the default filename and location if prompted. The script
checks both `/sdcard/Download` and XoBrowser's app-specific Downloads folder over
ADB. It records the matching directory and removes the randomly named test
file only after its full contents match.

Pass `--media` to play one-second H.264, VP8 and VP9 clips and decode an AAC tone.
The checks read the video dimensions, a decoded pixel, and the audio samples.
The [fixture generator](kiwi/tests/media/generate.sh) uses FFmpeg. The generated
samples are included so running the browser check does not require a host
FFmpeg installation.

Pass `--seek-480p` to check forward and backward seeks in two moving
854 × 480 clips, H.264 High Profile and VP9. A colored patch switches from
green to blue halfway through each clip. The check samples the decoded
pixels before and after both seeks to catch stale frames.

Pass `--webrtc` to send frames from a generated canvas to a second local
WebRTC peer and check the dimensions and color of the decoded VP8 frame.
Both peers run in the same page. They use no camera, microphone or external
signaling server.

## Check recovery after a memory trim

Finish setup in a dedicated Android 7 test profile, leave the display unlocked
and let this check switch apps. It opens a local page, fills in a draft, scrolls
to a fixed paragraph and presses Home. Once the page reports that it is hidden,
the script sends Android's `TRIM_MEMORY_COMPLETE` signal to the browser and
reopens the app through its launcher.

```sh
python3 kiwi/tests/run_recovery.py --serial emulator-5554 --test-profile \
  --timeout 900 --report /tmp/xobrowser-recovery.json
```

The check requires the same browser process and document to return with the
draft, session storage and scroll position intact. It samples memory before,
during and after the switch. This exercises a memory warning while the process
stays alive. Android can still kill processes under real memory pressure.

## Check scrolling on the phone

Download [the offline scroll test](kiwi/tests/phone_check.html) and open the
saved HTML file in XoBrowser. Tap **Start scroll check** and leave the screen
untouched. The page measures 192 animation callback intervals while scrolling
through a locally generated feed. It cancels the run if the screen size changes
or the tab goes into the background. **Save results as JSON** exports the
individual intervals and a summary. The page makes no network requests.

Compare several runs in portrait orientation with the same display and battery
settings. Lower median and 95th percentile intervals mean fewer delays between
callbacks. These values do not measure hardware refresh rate or touch latency.

## Startup and memory measurements

Use a disposable test profile with first-run setup complete and the screen
unlocked. The benchmark force-stops XoBrowser between rounds and opens local test
tabs. It leaves app data intact. Put Android platform tools on your PATH.

```sh
python3 kiwi/tests/run_benchmark.py --serial emulator-5554 --test-profile \
  --rounds 5 --settle 45 --timeout 900 --report /tmp/xobrowser-benchmark.json
```

Each round starts the stopped app, then opens the same workload with XoBrowser
running. Use `--rounds 1 --warm-links 10` to exercise repeated tab replacement.
The benchmark fails if the main browser process changes during a round.
It retries incomplete memory reports up to twice and records the number of
attempts with every sample. The host measures time from the ADB launch command to the first HTTP
request and to a callback after layout and two animation frames. The latter
includes ADB and loopback overhead. It does not measure physical display time.
The page also reports its own navigation time on the Android clock. After
each settling interval the script records proportional set size (PSS) from
Android 7 across the browser and its child processes.

Use `--articles` for a long feed with text, gradients, shadows and thumbnails
drawn in CSS. The default page is a two-column grid. Both use 80 items served
over loopback. Compare runs with the same workload.

Add `--scroll` to move down the page and back to the top in 64 steps.
To compare immediate scrolling with scrolling after the page has settled,
repeat the run with `--scroll-delay-ms 2500`. The delay runs on the Android
device after the first two animation frames. The separate `--settle` interval
runs on the host before it reads memory usage.

For a separate input test, use `--swipe` with the phone unlocked in portrait
and XoBrowser full-screen. After the page is ready, the host checks window
focus and sends one 650 ms upward swipe through Android. Leave the device
untouched during the test. The report records scroll positions and animation
callback gaps from the first movement to the last, including pauses. These
gaps measure callback pacing during a gesture. They do not measure physical
touch latency. Compare swipe runs separately from the scripted `--scroll` runs.

Android can deliver the load event while a new tab still has zero height.
The test waits for a visible, scrollable viewport and records any extra
frames in `viewportWaitFrames`. The 64 measured steps begin after that wait.
It checks every position and reports animation frame intervals in milliseconds, including the median and 95th percentile. Lower values mean
the page received callbacks more frequently. The test uses scripted
scrolling. It cannot measure touch latency or the refresh rate of a screen.

For the 480p target, check that Android sees all four cores, about 2 GiB
of RAM and a 480-pixel short edge. The emulator uses 480 × 854 at 240 dpi.
Look for CPU part 0xc07 and online CPUs 0-3. The Android 7 emulator can
start with only one CPU online even when configured for four.

```sh
adb -s emulator-5554 shell 'cat /sys/devices/system/cpu/online /proc/cpuinfo; head -1 /proc/meminfo; wm size; wm density'
python3 kiwi/tests/run_benchmark.py --serial emulator-5554 --test-profile \
  --scroll --rounds 3 --warm-links 2 --timeout 900 --report /tmp/xobrowser-scroll.json
```

Compare medians on the same device with matching profiles, screen size,
and background activity. Report emulator timings separately from
hardware measurements. Keep the JSON from incomplete runs separate.
