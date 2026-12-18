#!/usr/bin/env bash
# Regenerate the committed PNGs with librsvg's rsvg-convert and DejaVu Sans.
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

for spec in mdpi:103:21 hdpi:155:32 xhdpi:206:42 xxhdpi:309:63 xxxhdpi:412:84; do
    IFS=: read -r density width height <<<"$spec"
    dir=components/browser_ui/styles/android/java/res_chromium/drawable-$density
    rsvg-convert -w "$width" -h "$height" kiwi/brand/wordmark.svg -o "$dir/product_logo_name.png"
done

for scale in 1 2; do
    dir=chrome/app/theme/default_${scale}00_percent/chromium
    mkdir -p "$dir"
    for size in 16 32; do
        rsvg-convert -w "$((size * scale))" kiwi/brand/xobrowser.svg -o "$dir/product_logo_$size.png"
    done
    dimensions=(-w "$((97 * scale))" -h "$((22 * scale))")
    rsvg-convert "${dimensions[@]}" kiwi/brand/wordmark.svg -o "$dir/product_logo_name_22.png"
    rsvg-convert "${dimensions[@]}" -s kiwi/brand/on-dark.css kiwi/brand/wordmark.svg \
        -o "$dir/product_logo_name_22_white.png"
done
