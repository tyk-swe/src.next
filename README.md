# XoBrowser for Android 7

<img src="kiwi/brand/xobrowser.svg" width="80" height="80" alt="XoBrowser">

XoBrowser is a standalone Chromium **145.0.7632.161** build for
one **32-bit ARMv7-A phone with four Cortex-A7 cores** (up to 1.267 GHz),
2 GiB RAM and a 480p screen. It targets Android 7.0 and 7.1 (API 24 and 25).
The renderer requires NEON, VFPv4 and hardware integer division. An older
ARMv7 chip can accept the APK and still fail to execute it. The browser
requires OpenGL ES 2.0 and prefers ES 3 when available.

This build omits the browser extension engine, toolbar and extension manager.
Manifest V2 and V3 extensions cannot run or be installed. The browser uses its
built-in new tab, bookmarks and history pages even if an old extension overrode
them. Disable or export anything you need from your extensions before upgrading.

## Upgrading from this fork

The display name is **XoBrowser**. Version code `763216170` keeps
`com.kiwibrowser.browser.unofficial` so that an APK signed with the same
key can update this fork's Kiwi and XoBrowser builds in place. Install over the old
app to keep the profile. The official Kiwi app has a different package
and remains separate. Skip builds `763216110`, `763216130` and `763216140`.
The last two can time out waiting for graphics startup on a two-core
Android 7 device.

There is no automatic update channel. Google account sync is unavailable.

## Browser controls

* **Night mode** switches the browser theme and website darkening together.
  Turning it off restores the previous theme. **Desktop site** and **Open
  Developer Tools** are available from the same menu.
* **Block intrusive ads** controls Chromium's site-level intrusive-ad filter.
  It does not block every ad.
* Setup runs signed out. The new-tab page starts with Discover collapsed.

## Build

Use Linux x86-64 with Git, Python 3, and the
[Chromium Android build prerequisites](https://chromium.googlesource.com/chromium/src/+/1ba6b4b4e4cb978378390eaf8129d1c4e7a69cf8/docs/android_build_instructions.md).
Allow at least 100 GB of free space. ThinLTO also keeps an incremental link cache.
The ARMv7 build runs 32-bit V8 generators on
the host. On Ubuntu, make sure `gperf`, `libc6-i386`, and `lib32gcc-s1` are installed.

Run from this repository. Choose a dedicated build directory outside it.

```sh
python3 kiwi/build.py ../kiwi-build -j 16
```

The APK is written to
`../kiwi-build/src/out/XoBrowser/apks/ChromePublic.apk`. The profile turns off
Android debugging. Chromium still signs local builds with its public debug
key by default. Use that key only for disposable test installs.

The optimized profile uses ThinLTO, Chromium's Android sample profile and
the ARM startup order file. The build checks the profile before using it.
On a checkout that predates this change, run once online to fetch the
sample profile before using `--offline`. Use `--out Tune` to build in
`src/out/Tune` alongside an existing build in `src/out/XoBrowser`.

On ARMv7 devices with up to 2 GiB of RAM, XoBrowser also opts into Chromium's
partial low-end mode. It uses smaller caches for inactive web storage and
thread allocations, and avoids duplicate buffers during partial image decodes.
The mode also adjusts media buffering. It leaves site isolation intact.

The production profile compiles the compositor, Skia drawing code and
Viz display service for Cortex-A7. These targets keep Thumb-2 and Android's
softfp calling convention. Chromium's JavaScript engine keeps its runtime
CPU detection. The browser leaves CPU frequency and scheduling to Android.

On this phone, XoBrowser uses a short fade for the tab switcher and a
simpler menu. When there is no tab to restore, build 763216170 lets the
toolbar appear as the new-tab page loads. This avoids a black transition
after setup. Existing tabs and incognito restoration keep their usual draw
conditions. The hardware checks still work when Android takes cores offline.
Opening an HTTP or HTTPS link in a background tab queues it until you select it.
This leaves more resources for the visible page. The queued page needs a
connection when you first switch to it. Links opened in the foreground
still load immediately.

The `kiwi/` script paths and build state remain compatible with this fork.
To reuse a previous build output directory, pass its existing name with
`--out`. When migrating a build checkout, the script restores upstream files
listed in [kiwi/retired.list](kiwi/retired.list) only if it previously managed
them and they still match the saved versions. Modified local files are protected.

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

The build checks nine ThinLTO objects for the Cortex-A7 target, Thumb-2,
NEON, VFPv4 and integer division in both ARM and Thumb mode. Samples cover
compositing, painting, bitmap decoding, scheduling, page loading and text shaping.

The build runs `kiwi/verify_apk.py` after signing. It checks the package and
version, launcher, SDK and OpenGL ES requirements, signature, ZIP alignment,
V8 snapshot, ICU data, resource packs, DEX headers, Java backport, and 32-bit
ARM shared objects. It validates the indexes of all 83 base locale packs and
compares their translation IDs, including aliases, with the US English pack.
It checks native dependencies against the Android 7 system libraries.
It also compares the IDs of 21 manifest themes with the original release.
Android 7 can restore a window with its old theme ID after an in-place update.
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
adb install -r ../XoBrowser-armv7.apk
```

Keep a protected backup of the key. Android 7 requires the same signer for
updates. If you installed a debug-signed test build, back up any data you want
to keep before uninstalling it to switch signers.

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
directly on the device. Features that need newer system APIs, such as notification channels
and system autofill, are gated by OS version.

## Downloads on Android 7

With Android's Storage permission, XoBrowser can use the shared **Download**
folder. Without it, the default is
`Android/data/com.kiwibrowser.browser.unofficial/files/Download` on the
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
asynchronous history, video, or extension check. By default the page uses
30, 60, and 90 seconds respectively. The pass criteria stay the same.

Pass `--navigation` to navigate between two pages, read the values written
to session and local storage on the first page, and exercise the browser
history using a same-document back navigation.

Pass `--platform` to test a cookie round trip, IndexedDB across two
transactions, a Web Worker message, and an addition function compiled
from WebAssembly. The page removes its test cookie and database.

Pass `--download` to check a real download. Tap **Download a test file** on
the page and confirm the default filename and location if prompted. The script
checks both `/sdcard/Download` and XoBrowser's app-specific Downloads folder over
ADB. It records the matching directory and removes the randomly named test
file only after its full contents match.

Pass `--media` to also play a one-second H.264 clip and decode an AAC tone.
The checks read the video dimensions, a decoded pixel, and the audio samples.
The [fixture generator](kiwi/tests/media/generate.sh) uses FFmpeg. The generated
samples are included so running the browser check does not require a host
FFmpeg installation.

### Check an existing extension-enabled profile

Only the old Kiwi build can load the two [test fixtures](kiwi/tests/extensions).
On a disposable profile, install both unpacked fixtures in that old build.
Use `--extensions` to confirm both background contexts reply on loopback.
Install the XoBrowser APK over it and run `--no-extensions` on the same
profile. The latter requires that neither test marker appears.

```sh
python3 kiwi/tests/run_browser.py ../kiwi-build --serial emulator-5554 --extensions
adb -s emulator-5554 install -r ../XoBrowser-armv7.apk
python3 kiwi/tests/run_browser.py ../kiwi-build --serial emulator-5554 --no-extensions
```

The build also checks all four native extension flags and rejects the
extension implementation classes in the packaged DEX files.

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

The [Cortex-A7 test results](kiwi/measurements/CORTEX_A7.md) cover the
signed APK, profile migration, startup and scrolling on Android 7.0 and
7.1.1. Build 763216170 reached the cold page callback sooner than
763216150 on the emulator. The immediate scroll took longer. Test on the
target phone before drawing conclusions about smoothness.

The [earlier 480p measurements](kiwi/measurements/README.md) compare Kiwi
and XoBrowser 763216150 on a two-core emulator. They predate the Cortex-A7
profile.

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
extensions and background activity. Report emulator timings separately from
hardware measurements. Keep the JSON from incomplete runs separate.

## Profile retention across an upgrade

On a disposable device with first-run setup complete, use the same host and
device for both steps. Set `apk` to the update signed with the installed
app's key. Each test needs a new state file. Keep it until the check finishes.

```sh
python3 kiwi/tests/run_upgrade_probe.py seed --serial emulator-5554 --state /tmp/xobrowser-upgrade.json
adb -s emulator-5554 install -r "$apk"
python3 kiwi/tests/run_upgrade_probe.py check --serial emulator-5554 --state /tmp/xobrowser-upgrade.json
```

The first step writes synthetic values to a cookie, local storage and
IndexedDB on loopback, returns to the home screen and waits 35 seconds on
the device for asynchronous writes. Let this finish before installing the
upgrade. Force-stopping immediately can interrupt a pending cookie write.
The second step reads the values from the original
origin and removes the test records after a successful comparison. It
also reports the version code installed at each step.
