// Copyright 2026 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.components.browser_ui.share;

import android.content.ContentResolver;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.ImageDecoder;
import android.net.Uri;
import android.os.Build;

import org.chromium.build.annotations.NullMarked;
import org.chromium.build.annotations.Nullable;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;

/** Decodes a software bitmap for a preview, without modifying the attachment. */
@NullMarked
public final class ShareImageDecoder {
    interface Source {
        @Nullable InputStream open() throws IOException;
    }

    private ShareImageDecoder() {}

    static @Nullable Bitmap decode(ContentResolver resolver, Uri uri, int targetSizePx)
            throws IOException {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            return ImageDecoder.decodeBitmap(
                    ImageDecoder.createSource(resolver, uri),
                    (decoder, info, source) -> {
                        decoder.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE);
                        int sample =
                                sampleSize(
                                        info.getSize().getWidth(),
                                        info.getSize().getHeight(),
                                        targetSizePx);
                        if (sample > 1) decoder.setTargetSampleSize(sample);
                    });
        }
        return decodeStream(() -> resolver.openInputStream(uri), targetSizePx);
    }

    /** Decode an attachment already held in memory, keeping its encoded data intact. */
    public static @Nullable Bitmap decodeThumbnail(byte[] data, int targetSizePx) throws IOException {
        return decodeStream(() -> new ByteArrayInputStream(data), targetSizePx);
    }

    /** Before Android P, decodeStream produces software bitmaps by default. */
    static @Nullable Bitmap decodeStream(Source source, int targetSizePx) throws IOException {
        BitmapFactory.Options options = new BitmapFactory.Options();
        if (targetSizePx > 0) {
            options.inJustDecodeBounds = true;
            try (InputStream stream = source.open()) {
                if (stream == null) return null;
                BitmapFactory.decodeStream(stream, null, options);
            }
            if (options.outWidth <= 0 || options.outHeight <= 0) return null;
            options.inSampleSize = sampleSize(options.outWidth, options.outHeight, targetSizePx);
            options.inJustDecodeBounds = false;
        }

        // A provider can return a pipe that does not support mark/reset.
        try (InputStream stream = source.open()) {
            if (stream == null) return null;
            return BitmapFactory.decodeStream(stream, null, options);
        }
    }

    // Use a power of two so the longest edge fits within twice the FIT_CENTER preview size
    // without undershooting the size of the view. Zero requests the original resolution.
    private static int sampleSize(int width, int height, int targetSizePx) {
        if (targetSizePx <= 0) return 1;
        return Math.max(1, Integer.highestOneBit(Math.max(width, height) / targetSizePx));
    }
}
