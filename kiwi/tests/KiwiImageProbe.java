package org.chromium.components.browser_ui.share;

import android.graphics.Bitmap;
import android.graphics.Color;
import android.os.Build;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;

/** Exercise the actual share preview decoder on Android without opening a user's files. */
public final class KiwiImageProbe {
    public static void main(String[] args) throws Exception {
        if (Build.VERSION.SDK_INT != Integer.parseInt(args[0])) throw new AssertionError("SDK");
        Bitmap original = Bitmap.createBitmap(1600, 1200, Bitmap.Config.ARGB_8888);
        original.eraseColor(Color.BLUE);
        ByteArrayOutputStream encoded = new ByteArrayOutputStream();
        if (!original.compress(Bitmap.CompressFormat.PNG, 100, encoded)) {
            throw new AssertionError("Test PNG encoding failed");
        }
        original.recycle();
        byte[] png = encoded.toByteArray();
        ShareImageDecoder.Source source = () -> new ByteArrayInputStream(png);
        Bitmap preview = ShareImageDecoder.decodeStream(source, 72);
        Bitmap full = ShareImageDecoder.decodeStream(source, 0);
        if (preview == null || full == null || preview.getWidth() != 100 || preview.getHeight() != 75
                || preview.getPixel(49, 37) != Color.BLUE || full.getWidth() != 1600
                || full.getHeight() != 1200 || full.getPixel(800, 600) != Color.BLUE
                || preview.getAllocationByteCount() >= full.getAllocationByteCount() / 100) {
            throw new AssertionError("Preview dimensions, color or memory budget");
        }
        Bitmap attachment = ShareImageDecoder.decodeThumbnail(png, 256);
        if (attachment == null || attachment.getWidth() != 400 || attachment.getHeight() != 300
                || attachment.getPixel(200, 150) != Color.BLUE
                || ShareImageDecoder.decodeThumbnail(new byte[7], 256) != null) {
            throw new AssertionError("Attachment preview mismatch");
        }
        if (ShareImageDecoder.decodeStream(() -> new ByteArrayInputStream(new byte[7]), 72) != null
                || ShareImageDecoder.decodeStream(() -> null, 72) != null) {
            throw new AssertionError("Missing or invalid image should give an empty preview");
        }
        System.out.println("PASS API " + Build.VERSION.SDK_INT + " fullBytes="
                + full.getAllocationByteCount() + " previewBytes=" + preview.getAllocationByteCount()
                + " attachmentBytes=" + attachment.getAllocationByteCount());
    }
}
