// Copyright 2025 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.url_constants;

import static org.chromium.chrome.browser.url_constants.UrlConstantResolver.getOriginalNativeNtpGurl;
import static org.chromium.chrome.browser.url_constants.UrlConstantResolver.getOriginalNonNativeNtpGurl;

import org.junit.Assert;
import org.junit.Test;
import org.junit.runner.RunWith;

import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.components.embedder_support.util.UrlConstants;
import org.chromium.components.embedder_support.util.UrlUtilities;
import org.chromium.url.GURL;

/** Unit tests for XoBrowser's built-in pages. */
@RunWith(BaseRobolectricTestRunner.class)
public class UrlConstantResolverUnitTest {
    @Test
    public void testBuiltInUrls() {
        UrlConstantResolver resolver = new UrlConstantResolver();
        Assert.assertEquals(UrlConstants.NTP_URL, resolver.getNtpUrl());
        Assert.assertEquals(UrlConstants.BOOKMARKS_NATIVE_URL, resolver.getBookmarksPageUrl());
        Assert.assertEquals(UrlConstants.NATIVE_HISTORY_URL, resolver.getHistoryPageUrl());
        Assert.assertSame(getOriginalNativeNtpGurl(), resolver.getNtpGurl());
    }

    @Test
    public void testGetOriginalNativeNtpGurl() {
        GURL ntpGurl;
        try {
            ntpGurl = getOriginalNativeNtpGurl();
        } catch (GURL.BadSerializerVersionException be) {
            Assert.fail(
                    "Serialized value for native ntpGurl in UrlConstants has a stale serializer"
                            + " version");
            return;
        }

        Assert.assertTrue(ntpGurl.isValid());
        Assert.assertEquals(UrlConstants.NTP_HOST, ntpGurl.getHost());
        Assert.assertEquals(UrlConstants.CHROME_NATIVE_SCHEME, ntpGurl.getScheme());
        Assert.assertTrue(UrlUtilities.isNtpUrl(ntpGurl));
    }

    @Test
    public void testGetOriginalNonNativeNtpGurl() {
        GURL ntpGurl;
        try {
            ntpGurl = getOriginalNonNativeNtpGurl();
        } catch (GURL.BadSerializerVersionException be) {
            Assert.fail(
                    "Serialized value for non-native ntpGurl in UrlConstants has a stale serializer"
                            + " version");
            return;
        }

        Assert.assertTrue(ntpGurl.isValid());
        Assert.assertEquals(UrlConstants.NTP_HOST, ntpGurl.getHost());
        Assert.assertEquals(UrlConstants.CHROME_SCHEME, ntpGurl.getScheme());
        Assert.assertTrue(UrlUtilities.isNtpUrl(ntpGurl));
    }
}
