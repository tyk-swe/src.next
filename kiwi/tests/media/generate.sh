#!/bin/sh
# Generate one second of solid green video with a mono 440 Hz test tone.
set -eu
cd "$(dirname "$0")"
ffmpeg -hide_banner -loglevel error -filter_threads 1 \
    -f lavfi -i 'color=c=green:s=64x48:r=5:d=1' \
    -f lavfi -i 'sine=f=440:sample_rate=44100:duration=1' \
    -map 0:v -map 1:a -c:v libx264 -pix_fmt yuv420p -threads 1 \
    -profile:v baseline -preset ultrafast -c:a aac -b:a 24k -ac 1 \
    -movflags +faststart -y green.mp4
ffmpeg -hide_banner -loglevel error -i green.mp4 -vn -c:a copy -y tone.m4a

for codec in vp8 vp9; do
    encoder=libvpx
    if [ "$codec" = vp9 ]; then encoder=libvpx-vp9; fi
    ffmpeg -hide_banner -loglevel error -i green.mp4 -an -c:v "$encoder" \
        -threads 1 -pix_fmt yuv420p -fflags +bitexact -flags:v +bitexact \
        -y "green-$codec.webm"
done

# A moving 480p picture with a green marker for 12 frames, then blue for 12.
# Two keyframes exercise seeking in both directions on Android software decoders.
for codec in h264 vp9; do
    if [ "$codec" = h264 ]; then
        set -- -c:v libx264 -profile:v high -bf 3 -preset fast -crf 27 \
            -movflags +faststart -y seek-480p.mp4
    else
        set -- -c:v libvpx-vp9 -b:v 0 -crf 32 -deadline good -cpu-used 4 -y seek-480p.webm
    fi
    ffmpeg -nostdin -hide_banner -loglevel error -filter_threads 1 \
        -f lavfi -i 'testsrc2=size=854x480:rate=24:duration=1' -an -threads 1 \
        -vf "drawbox=x=0:y=0:w=64:h=64:color=green:t=fill,drawbox=x=0:y=0:w=64:h=64:color=blue:t=fill:enable='gte(n,12)'" \
        -pix_fmt yuv420p -g 12 -fflags +bitexact -flags:v +bitexact "$@"
done
