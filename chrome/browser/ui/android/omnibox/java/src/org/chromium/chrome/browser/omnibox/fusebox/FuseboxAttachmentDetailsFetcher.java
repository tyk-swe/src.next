// Copyright 2025 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.omnibox.fusebox;

import static org.chromium.build.NullUtil.assumeNonNull;

import android.content.ContentResolver;
import android.content.Context;
import android.database.Cursor;
import android.graphics.Bitmap;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.os.Build;
import android.provider.OpenableColumns;
import android.text.TextUtils;
import android.util.Size;

import org.chromium.base.Callback;
import org.chromium.base.FileUtils;
import org.chromium.base.task.AsyncTask;
import org.chromium.build.annotations.NullMarked;
import org.chromium.build.annotations.Nullable;
import org.chromium.chrome.browser.omnibox.fusebox.FuseboxAttachmentRecyclerViewAdapter.FuseboxAttachmentType;
import org.chromium.components.browser_ui.share.ShareImageDecoder;

import java.io.IOException;
import java.io.InputStream;

/**
 * An AsyncTask that fetches attachment details (thumbnail, title, and description) from a content
 * URI.
 *
 * <p>Note: we're using Optional, because AsyncTask is explicitly @NonNull - and we need a way to
 * Handle cases where we cannot access the content.
 */
@NullMarked
class FuseboxAttachmentDetailsFetcher extends AsyncTask<Boolean> {

    private static final int THUMBNAIL_BITMAP_EDGE_SIZE = 256;
    private final Context mContext;
    private final ContentResolver mContentResolver;
    private final Uri mUri;
    private final @FuseboxAttachmentType int mType;
    private final Callback<FuseboxAttachment> mCallback;
    private @Nullable Drawable mThumbnail;
    private @Nullable String mTitle;
    private @Nullable String mMimeType;
    private byte @Nullable [] mData;

    FuseboxAttachmentDetailsFetcher(
            Context context,
            ContentResolver contentResolver,
            Uri uri,
            @FuseboxAttachmentType int type,
            Callback<FuseboxAttachment> callback) {
        mContext = context;
        mContentResolver = contentResolver;
        mUri = uri;
        mType = type;
        mCallback = callback;
    }

    @Override
    protected Boolean doInBackground() {
        try {
            return readAttachment();
        } catch (IOException | SecurityException e) {
            // A temporary URI grant may expire before the background task starts.
            return false;
        }
    }

    private boolean readAttachment() throws IOException {
        String title = null;
        try (Cursor cursor = mContentResolver.query(mUri, null, null, null, null)) {
            if (cursor != null && cursor.moveToFirst()) {
                int index = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME);
                if (index >= 0) title = cursor.getString(index);
            }
        }
        if (TextUtils.isEmpty(title)) title = mUri.getLastPathSegment();
        String mimeType = mContentResolver.getType(mUri);
        if (TextUtils.isEmpty(title) || TextUtils.isEmpty(mimeType)) return false;

        byte[] data;
        try (InputStream input = mContentResolver.openInputStream(mUri)) {
            if (input == null) return false;
            data = FileUtils.readStream(input);
        }

        mThumbnail = loadThumbnail(assumeNonNull(mimeType), data);
        mTitle = title;
        mMimeType = mimeType;
        mData = data;

        return true;
    }

    private @Nullable Drawable loadThumbnail(String mimeType, byte[] data) {
        try {
            Bitmap bitmap;
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                bitmap =
                        mContentResolver.loadThumbnail(
                                mUri,
                                new Size(THUMBNAIL_BITMAP_EDGE_SIZE, THUMBNAIL_BITMAP_EDGE_SIZE),
                                null);
            } else {
                if (!mimeType.startsWith("image/")) return null;
                // Reuse the attachment bytes without reopening the URI or decoding at full size.
                bitmap = ShareImageDecoder.decodeThumbnail(data, THUMBNAIL_BITMAP_EDGE_SIZE);
            }
            return bitmap == null ? null : new BitmapDrawable(mContext.getResources(), bitmap);
        } catch (IOException | SecurityException e) {
            // A preview is optional for both camera and file attachments.
            return null;
        }
    }

    @Override
    protected void onPostExecute(Boolean result) {
        if (result == null || !result) return;

        FuseboxAttachment attachment;
        if (mType == FuseboxAttachmentType.ATTACHMENT_IMAGE) {
            attachment =
                    FuseboxAttachment.forCameraImage(
                            mThumbnail,
                            assumeNonNull(mTitle),
                            assumeNonNull(mMimeType),
                            assumeNonNull(mData));
        } else {
            attachment =
                    FuseboxAttachment.forFile(
                            mThumbnail,
                            assumeNonNull(mTitle),
                            assumeNonNull(mMimeType),
                            assumeNonNull(mData));
        }
        mCallback.onResult(attachment);
    }
}
