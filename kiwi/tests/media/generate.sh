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
