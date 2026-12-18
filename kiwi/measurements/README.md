# XoBrowser on a 480p Android 7 phone

## Chromium 145 baseline

[XoBrowser 763216150](https://github.com/tyk-swe/src.next/tree/fe104a5ed94ff038ec00ae18da03851ef1036024)
was compared with this fork's Kiwi 763216120. Both used Chromium
145.0.7632.161, Android 7.0, two online ARMv7 cores, 2 GiB RAM and
480 × 854 pixels at 240 dpi. The signed APK shrank from 187,875,577
bytes to 179,256,741 bytes.

The table shows median total proportional set size (PSS), including the
browser and child processes. Each row represents ten paired observations.

| Starting profile | Navigation | Kiwi | XoBrowser | Reduction |
| --- | --- | ---: | ---: | ---: |
| No extensions | Cold start | 124.6 MiB | 115.0 MiB | 7.7% |
| No extensions | Warm link | 141.6 MiB | 118.0 MiB | 16.7% |
| Two extensions in Kiwi | Cold start | 141.6 MiB | 115.7 MiB | 18.3% |
| Two extensions in Kiwi | Warm link | 158.3 MiB | 118.0 MiB | 25.5% |

The [80 recorded navigations](763216150.csv) include host timings, page
timings, memory and replies from the two test extensions. The test page
ran on loopback. Each pair started with copies of one profile. The
emulators swapped host CPU assignments after five rounds. A cold start
stopped the browser while keeping its data. A warm link ran in the same
browser process. PSS was sampled after a 45-second settling interval.

The host checked the page color every two seconds. The `first_seen_ms`
and `last_miss_ms` columns bracket the observed change. Warm-link median
differences were smaller than the sampling interval. Android used a
simulated clock tied to emulated CPU instructions. The `navigation_ms`
column uses that clock. The other time columns use host time and include
ADB overhead. These measurements cannot predict real phone latency.

The SHA-256 digest of the signed 763216150 test APK is
`e9a974dfb13bbe06678419fd0a4d113d3c4bac1fd4be0218dde6d82d7b7c6f45`.
