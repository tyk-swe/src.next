# XoBrowser 763216220 component checks

These tests cover the ARMv7 build of Chromium 145.0.7632.161. The Android
emulator guests ran 7.0 (API 24) and 7.1.1 (API 25), each with four online
Cortex-A7 cores, 2 GiB of RAM and a 480 × 854 display at 240 dpi. Emulation
cannot predict battery use, input latency or frame rate on a physical phone.

## Input and tab previews

An isolated Java and JNI comparison exercised one, two and three pointers,
offsets, historical positions, contact axes, pressure, orientation and tilt.
Both paths returned matching results for 300 inputs on each Android version.
The timing loop measured the primary sample transfer only, using a synthetic
native consumer. It alternated two implementations over nine measured batches
of 2,048 events after three warm-up batches.

| Android | Previous median CPU time per event | Batched primary pointer |
| --- | ---: | ---: |
| 7.0 | 69.97 µs | 44.66 µs |
| 7.1.1 | 90.13 µs | 48.93 µs |

The compiled EventForwarder Java code has no array allocations in
`sendTouchEvent`. The two-pointer and batched-motion tests in
`EventForwarderTest` passed on both Nougat SDKs with Robolectric.

A separate dispatch comparison ran 120 single-finger moves with mocked
boundaries on each SDK. Both versions forwarded all 120 moves. The counts
below measure calls, and are independent of the timing loop above.

| Operation | Before | After |
| --- | ---: | ---: |
| Check whether the page is destroyed | 240 | 120 |
| Read the top-level window | 240 | 120 |
| Look up the gesture manager | 120 | 0 |
| Report input-hint metrics | 120 | 0 |
| Get pointer count in the filter | 240 | 120 |
| Get pointer type in the filter | 360 | 120 |

The JPEG test used the file-reading methods from `TabContentManager` with a
temporary file location. Sampling a 480 × 640 JPEG for a 60 × 80 preview
used 19,200 bytes, compared with 1,228,800 bytes for the full bitmap. Both
guests returned the expected colors and sizes, handled missing and malformed
files, and completed 24 repeated reads with no retained file descriptors.

### ETC1 preview encoding

The encoder compares 32 × 4 pixel regions against their neighbors and
reuses the previous result only for an exact match. The comparison used
the original size-optimized encoder and the speed-optimized version with
reuse. Both ran in one ARMv7 process with ThinLTO at O2. They alternated
order, discarding two warm-up pairs before taking the median thread CPU
time of seven pairs. Every 480 × 854 sample produced identical bytes.

| Sample | Android 7.0 before / after | Android 7.1.1 before / after |
| --- | ---: | ---: |
| Shortcut controls | 270.3 / 37.2 ms | 271.6 / 36.9 ms |
| Settings page | 269.1 / 40.6 ms | 271.9 / 40.8 ms |
| Wallpaper | 269.5 / 165.7 ms | 271.5 / 165.9 ms |
| Pseudorandom pixels | 269.4 / 166.5 ms | 269.6 / 166.6 ms |

This measures compression alone. Capture, disk I/O, rendering and the
switcher animation are outside the timed region. A separate host comparison
checked 3,434 cases including partial blocks and different row strides.

### Address bar

In the simulated Nougat message queue, warmup created nine suggestion rows
in the first second, down from 22. After a simulated one-second UI stall,
one row ran immediately instead of all 22. A default row was available on
the first lookup. Address suggestions queried the bookmark state once per
row, down from twice. Search suggestions made no bookmark query. The
package manager was first queried for a dialer when a call action appeared.

## Local request filtering

The comparison used the matcher from `50c178f7` and the optimized matcher
from `fff3c6b6`, with the same compressed EasyList and EasyPrivacy inputs.
Both ARM implementations ran in one process under Cortex-A7
QEMU user-mode emulation. The order alternated between trials. The table
gives median thread CPU times after discarding the first two of 11 trials.

| URL mix | Before | After | Decisions per pass |
| --- | ---: | ---: | --- |
| 20 ordinary resources | 8.26 µs | 2.84 µs | All allowed |
| 8 tracker resources | 28.44 µs | 3.66 µs | All blocked |

The times cover one matcher invocation, excluding networking, parsing the
response and rendering. The optimized embedded rule table is 3,338,772 bytes.
A separate API 24 test loaded the embedded table and passed all ten decisions,
including exceptions. Run the host correctness checks and timing mixes from
the repository root.

```sh
python3 services/network/xobrowser/run_tests.py
python3 services/network/xobrowser/run_tests.py --sanitize
python3 services/network/xobrowser/run_tests.py --benchmark
```

## Android behavior

* **Toolbar redraws.** An API 24 comparison reproduced a stale capture after
  a same-size text or color change. The corrected layouts passed 92 checks
  with hardware acceleration and 92 in software, including clipped children,
  coalesced changes and suppressed captures.
* **New tab shortcuts.** The shortcut row rendered without clipped labels
  on both guests at font scales 1.0, 1.15, 1.3 and 1.6 in a standalone
  layout test. At 1.6 the three English labels used separate full-width rows.
* **Downloads.** Two temporary applications tested the compiled Chrome file
  provider with the browser's file-path configuration. A receiver with no
  storage permission read the 35-byte test file through a URI grant on both
  guests. The test passed for the app-specific directory without storage
  access and the public Download folder with both read and write access.
* **Media.** The browser's ARM FFmpeg and Opus libraries decoded H.264 and
  AAC on both guests. All 24 frames of the 854 × 480 High Profile clip
  matched the reference YUV checksum `60f2ba85`. Both runs produced 45,056
  audio samples. Regenerate the clip locally and compare its host decode
  with the device using `kiwi/tests/run_media_probe.py` with `--480p`.
  Encoder versions can change the checksum.

## Focused Java tests

The following tests passed with Chromium's Robolectric runner in a separate
host harness using the pinned Android dependencies. The Night mode tests
used mock preferences at the native boundary and placeholder resource IDs
for three unused labels. Suggestion tests used serialized URL fixtures and
placeholder drawable IDs. The startup, tab creation, launcher, phone menu
and hub tests used the compiled browser Java libraries. The menu and hub
tests loaded the compiled resource table with a test application. Hub tests
used an AppCompat activity with the tabbed browser theme. Menu and tab
creation tests used serialized URLs in place of the host native URL parser.
Values are cases per SDK.

| Test class | API 24 | API 25 |
| --- | ---: | ---: |
| DeferredStartupHandlerTest | 8 | 8 |
| ChildProcessConnectionTest | 5 | 5 |
| WebContentsDarkModeControllerUnitTest | 4 | 4 |
| ViewResourceLayoutUnitTest | 2 | 2 |
| EventForwarderTest | 2 | 2 |
| ContentViewTest, touch cases | 4 | 4 |
| PreWarmingRecycledViewPoolTest | 12 | 12 |
| BasicSuggestionProcessorUnitTest | 17 | 17 |
| OmniboxActionFactoryImplUnitTest | 7 | 7 |
| LauncherShortcutActivityTest | 2 | 4 |
| FirstRunFlowSequencerTest | 5 | 5 |
| AppLaunchDrawBlockerUnitTest, Nougat cases | 3 | 3 |
| ChromeTabCreatorUnitTest | 7 | 7 |
| DeviceAuthenticatorBridgeTest | 4 | 4 |
| TabbedAppMenuPropertiesDelegateUnitTest, Nougat cases | 5 | 5 |
| HubLayoutUnitTest | 56 | 56 |

The Android Runtime (ART) probe also resolved 147 classes from the final
R8 output on each ARM guest without starting the browser. Both DEX files
matched the corresponding entries in the signed test package. R8 merged
the toolbar's resource coordinator base into its concrete subclass, so the
probe resolves that subclass and ignores the mapping marker for the removed
base. The probe still requires all selected manifest components to load.

These component tests are separate from installing and exercising the
complete APK. Use the [browser smoke test](../../README.md#browser-smoke-test)
for end-to-end validation and the [offline scroll check](../tests/phone_check.html)
to measure callback pacing on the phone.
