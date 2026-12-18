// Copyright 2025 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.url_constants;

import org.chromium.build.annotations.NullMarked;
import org.chromium.components.embedder_support.util.UrlConstants;
import org.chromium.url.GURL;

/** Provides the built-in Android pages, including during pre-native startup. */
@NullMarked
public class UrlConstantResolver {
    private static final String SERIALIZED_NATIVE_NTP_URL =
            "82,1,true,0,13,0,-1,0,-1,16,6,0,-1,22,1,0,-1,0,-1,false,false,chrome-native://newtab/";
    private static final String SERIALIZED_NTP_URL =
            "73,1,true,0,6,0,-1,0,-1,9,6,0,-1,15,1,0,-1,0,-1,false,false,chrome://newtab/";

    private static final GURL NATIVE_NTP_GURL = deserializeGurlString(SERIALIZED_NATIVE_NTP_URL);
    private static final GURL NTP_GURL = deserializeGurlString(SERIALIZED_NTP_URL);

    public String getNtpUrl() {
        return getOriginalNativeNtpUrl();
    }

    public String getBookmarksPageUrl() {
        return getOriginalNativeBookmarksUrl();
    }

    public String getHistoryPageUrl() {
        return getOriginalNativeHistoryUrl();
    }

    public GURL getNtpGurl() {
        return NATIVE_NTP_GURL;
    }

    /** Returns the native URL for the New Tab Page. */
    public static String getOriginalNativeNtpUrl() {
        return UrlConstants.NTP_URL;
    }

    /** Returns the native URL for the bookmarks page. */
    public static String getOriginalNativeBookmarksUrl() {
        return UrlConstants.BOOKMARKS_NATIVE_URL;
    }

    /** Returns the native URL for the history page. */
    public static String getOriginalNativeHistoryUrl() {
        return UrlConstants.NATIVE_HISTORY_URL;
    }

    /** Returns the non-native URL for the New Tab Page. */
    public static String getOriginalNonNativeNtpUrl() {
        return UrlConstants.NTP_NON_NATIVE_URL;
    }

    /** Returns the non-native URL for the bookmarks page. */
    public static String getOriginalNonNativeBookmarksUrl() {
        return UrlConstants.BOOKMARKS_URL;
    }

    /** Returns the non-native URL for the history page. */
    public static String getOriginalNonNativeHistoryUrl() {
        return UrlConstants.HISTORY_URL;
    }

    /**
     * Returns the {@link GURL} for the native NTP.
     *
     * <p>This is guaranteed to be available pre-native.
     */
    public static GURL getOriginalNativeNtpGurl() {
        return NATIVE_NTP_GURL;
    }

    /**
     * Returns the non-native {@link GURL} for the non-native NTP.
     *
     * <p>This is guaranteed to be available pre-native.
     */
    public static GURL getOriginalNonNativeNtpGurl() {
        return NTP_GURL;
    }

    private static GURL deserializeGurlString(String serializedGurl) {
        return GURL.deserializeLatestVersionOnly(serializedGurl.replace(',', '\0'));
    }
}
