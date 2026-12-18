// Copyright 2025 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.url_constants;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotEquals;
import static org.junit.Assert.assertNotNull;
import static org.mockito.Mockito.when;

import static org.chromium.chrome.browser.url_constants.UrlConstantResolver.getOriginalNativeBookmarksUrl;
import static org.chromium.chrome.browser.url_constants.UrlConstantResolver.getOriginalNativeHistoryUrl;
import static org.chromium.chrome.browser.url_constants.UrlConstantResolver.getOriginalNativeNtpUrl;

import org.junit.After;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.Mock;
import org.mockito.junit.MockitoJUnit;
import org.mockito.junit.MockitoRule;

import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.chrome.browser.profiles.Profile;
import org.chromium.url.GURL;

/** Unit tests for {@link UrlConstantResolverFactory}. */
@RunWith(BaseRobolectricTestRunner.class)
public class UrlConstantResolverFactoryUnitTest {
    @Rule public MockitoRule mMockitoRule = MockitoJUnit.rule();

    @Mock private Profile mProfile;

    private static final String SERIALIZED_NATIVE_NTP_URL =
            "82,1,true,0,13,0,-1,0,-1,16,6,0,-1,22,1,0,-1,0,-1,false,false,chrome-native://newtab/";

    private GURL mNativeNtpGurl;

    @Before
    public void setUp() {
        mNativeNtpGurl = deserializeGurlString(SERIALIZED_NATIVE_NTP_URL);
    }

    private static GURL deserializeGurlString(String serializedGurl) {
        return GURL.deserializeLatestVersionOnly(serializedGurl.replace(',', '\0'));
    }

    @After
    public void tearDown() throws Exception {
        UrlConstantResolverFactory.resetResolvers();
    }

    @Test
    public void testGetForProfile_NullProfile() {
        UrlConstantResolver resolver = UrlConstantResolverFactory.getForProfile(null);
        assertNotNull(resolver);
    }

    @Test
    public void testGetForProfile_RegularProfile() {
        UrlConstantResolver originalResolver = UrlConstantResolverFactory.getForProfile(null);
        UrlConstantResolver profileResolver = UrlConstantResolverFactory.getForProfile(mProfile);
        assertEquals(originalResolver, profileResolver);
    }

    @Test
    public void testGetForProfile_IncognitoProfile() {
        UrlConstantResolver originalResolver = UrlConstantResolverFactory.getForProfile(mProfile);

        when(mProfile.isOffTheRecord()).thenReturn(true);
        UrlConstantResolver incognitoResolver = UrlConstantResolverFactory.getForProfile(mProfile);

        assertNotEquals(originalResolver, incognitoResolver);
    }

    @Test
    public void testSetForTesting() {
        UrlConstantResolver testResolver = new UrlConstantResolver();
        UrlConstantResolverFactory.setForTesting(testResolver);

        assertEquals(testResolver, UrlConstantResolverFactory.getForProfile(null));
        assertEquals(testResolver, UrlConstantResolverFactory.getForProfile(mProfile));

        when(mProfile.isOffTheRecord()).thenReturn(true);
        assertEquals(testResolver, UrlConstantResolverFactory.getForProfile(mProfile));
    }

    @Test
    public void testBuiltInPagesBeforeNativeStartup() {
        for (boolean privateMode : new boolean[] {false, true}) {
            when(mProfile.isOffTheRecord()).thenReturn(privateMode);
            UrlConstantResolver resolver = UrlConstantResolverFactory.getForProfile(mProfile);
            assertEquals(mNativeNtpGurl, resolver.getNtpGurl());
            assertEquals(getOriginalNativeNtpUrl(), resolver.getNtpUrl());
            assertEquals(getOriginalNativeBookmarksUrl(), resolver.getBookmarksPageUrl());
            assertEquals(getOriginalNativeHistoryUrl(), resolver.getHistoryPageUrl());
        }
    }
}
