#!/usr/bin/env bash
# Regenerate the committed Android density bitmaps with librsvg's rsvg-convert.
set -euo pipefail
cd "$(dirname "$0")/../.."
for pair in mdpi:48 hdpi:72 xhdpi:96 xxhdpi:144 xxxhdpi:192; do
    density=${pair%:*}
    size=${pair#*:}
    icon=chrome/android/java/res_chromium_base/mipmap-$density/app_icon.png
    welcome=components/browser_ui/styles/android/java/res_chromium/drawable-$density/fre_product_logo.png
    rsvg-convert --width "$size" --height "$size" kiwi/brand/xobrowser.svg -o "$icon"
    cp "$icon" "$welcome"
done
