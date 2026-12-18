// Copyright 2025 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.url_constants;

import static org.chromium.chrome.browser.url_constants.UrlConstantResolver.getOriginalNativeNtpGurl;
import static org.chromium.chrome.browser.url_constants.UrlConstantResolver.getOriginalNativeNtpUrl;

import androidx.annotation.VisibleForTesting;

import org.chromium.base.ResettersForTesting;
import org.chromium.build.annotations.NullMarked;
import org.chromium.build.annotations.Nullable;
import org.chromium.chrome.browser.profiles.Profile;
import org.chromium.chrome.browser.url_constants.UrlConstantResolver.PreNativeGurlHolder;

/** Keeps separate built-in page resolvers for regular and incognito profiles. */
@NullMarked
public class UrlConstantResolverFactory {
    private static @Nullable PreNativeGurlHolder sPreNativeNtpGurl;
    private static @Nullable UrlConstantResolver sOriginalResolver;
    private static @Nullable UrlConstantResolver sIncognitoResolver;
    private static @Nullable UrlConstantResolver sResolverForTesting;

    // Prevent instantiation.
    private UrlConstantResolverFactory() {}

    public static UrlConstantResolver getForProfile(@Nullable Profile profile) {
        if (sResolverForTesting != null) {
            return sResolverForTesting;
        }

        if (profile == null || !profile.isOffTheRecord()) {
            return getOriginalResolver();
        }

        return getIncognitoResolver();
    }

    /**
     * Returns the resolver associated with the primary profile. Should be used for pre-native
     * functionality.
     */
    public static UrlConstantResolver getOriginalResolver() {
        if (sOriginalResolver == null) {
            sOriginalResolver = buildResolver();
        }
        return sOriginalResolver;
    }

    /**
     * Returns the resolver associated with the incognito profile. Should be used for pre-native
     * functionality.
     */
    public static UrlConstantResolver getIncognitoResolver() {
        if (sIncognitoResolver == null) {
            sIncognitoResolver = buildResolver();
        }
        return sIncognitoResolver;
    }

    private static UrlConstantResolver buildResolver() {
        // Only the native new-tab URL is needed before the browser library loads.
        UrlConstantResolver resolver = new UrlConstantResolver();
        resolver.registerPreNativeGurl(getOriginalNativeNtpUrl(), getPreNativeNtpGurlHolder());
        return resolver;
    }

    public static void setForTesting(UrlConstantResolver resolver) {
        sResolverForTesting = resolver;
        ResettersForTesting.register(() -> sResolverForTesting = null);
    }

    @VisibleForTesting
    public static void resetResolvers() {
        sOriginalResolver = null;
        sIncognitoResolver = null;
    }

    private static PreNativeGurlHolder getPreNativeNtpGurlHolder() {
        if (sPreNativeNtpGurl == null) {
            sPreNativeNtpGurl = buildPreNativeNtpGurlHolder();
        }
        return sPreNativeNtpGurl;
    }

    private static PreNativeGurlHolder buildPreNativeNtpGurlHolder() {
        return new PreNativeGurlHolder(getOriginalNativeNtpGurl(), /* gurlOverride= */ null);
    }
}
