// Copyright 2021 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.night_mode;

import static org.mockito.ArgumentMatchers.anyBoolean;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.notNull;

import android.content.Context;

import org.junit.After;
import org.junit.Assert;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.Mock;
import org.mockito.Mockito;
import org.mockito.junit.MockitoJUnit;
import org.mockito.junit.MockitoRule;
import org.robolectric.annotation.Config;

import org.chromium.base.metrics.RecordHistogram;
import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.chrome.browser.preferences.ChromePreferenceKeys;
import org.chromium.chrome.browser.preferences.ChromeSharedPreferences;
import org.chromium.chrome.browser.profiles.Profile;
import org.chromium.chrome.browser.profiles.ProfileManager;
import org.chromium.components.browser_ui.site_settings.AutoDarkMetrics.AutoDarkSettingsChangeSource;
import org.chromium.components.browser_ui.site_settings.WebsitePreferenceBridge;
import org.chromium.components.browser_ui.site_settings.WebsitePreferenceBridgeJni;
import org.chromium.components.content_settings.ContentSetting;
import org.chromium.components.content_settings.ContentSettingsType;
import org.chromium.ui.util.ColorUtils;
import org.chromium.url.GURL;

/** Unit tests for {@link WebContentsDarkModeController}. */
@RunWith(BaseRobolectricTestRunner.class)
@Config(manifest = Config.NONE)
@SuppressWarnings("DoNotMock") // Mocking GURL
public class WebContentsDarkModeControllerUnitTest {

    @Rule public final MockitoRule mMockitoRule = MockitoJUnit.rule();
    @Mock WebsitePreferenceBridge.Natives mMockWebsitePreferenceBridgeJni;
    @Mock Profile mMockProfile;
    @Mock GURL mMockGurl;
    @Mock Context mMockContext;

    boolean mIsGlobalSettingsEnabled;
    @ContentSetting int mIsAutoDarkEnabledForUrlContentSettingValue;

    @Before
    public void setup() {
        WebsitePreferenceBridgeJni.setInstanceForTesting(mMockWebsitePreferenceBridgeJni);

        ProfileManager.setLastUsedProfileForTesting(mMockProfile);

        Mockito.doAnswer(
                        invocation -> {
                            mIsGlobalSettingsEnabled = (boolean) invocation.getArguments()[2];
                            return null;
                        })
                .when(mMockWebsitePreferenceBridgeJni)
                .setContentSettingEnabled(
                        eq(mMockProfile),
                        eq(ContentSettingsType.AUTO_DARK_WEB_CONTENT),
                        anyBoolean());
        Mockito.doAnswer(invocation -> mIsGlobalSettingsEnabled)
                .when(mMockWebsitePreferenceBridgeJni)
                .isContentSettingEnabled(
                        eq(mMockProfile), eq(ContentSettingsType.AUTO_DARK_WEB_CONTENT));
        Mockito.doAnswer(
                        invocation -> {
                            mIsAutoDarkEnabledForUrlContentSettingValue =
                                    (int) invocation.getArguments()[4];
                            return null;
                        })
                .when(mMockWebsitePreferenceBridgeJni)
                .setContentSettingDefaultScope(
                        eq(mMockProfile),
                        eq(ContentSettingsType.AUTO_DARK_WEB_CONTENT),
                        notNull(),
                        notNull(),
                        anyInt());
        Mockito.doAnswer(invocation -> mIsAutoDarkEnabledForUrlContentSettingValue)
                .when(mMockWebsitePreferenceBridgeJni)
                .getContentSetting(
                        eq(mMockProfile),
                        eq(ContentSettingsType.AUTO_DARK_WEB_CONTENT),
                        notNull(),
                        notNull());
    }

    @After
    public void tearDown() {
        ChromeSharedPreferences.getInstance().removeKey(ChromePreferenceKeys.UI_THEME_SETTING);
        WebContentsDarkModeController.clearNightModeOverride();
        ColorUtils.setInNightModeForTesting(false);
    }

    private void allowNightModeChanges() {
        Mockito.when(
                        mMockWebsitePreferenceBridgeJni.isContentSettingUserModifiable(
                                mMockProfile, ContentSettingsType.AUTO_DARK_WEB_CONTENT))
                .thenReturn(true);
    }

    @Test
    @Config(sdk = {24, 25})
    public void menuDarkensBrowserAndWebsitesThenRestoresDayTheme() {
        allowNightModeChanges();
        ChromeSharedPreferences.getInstance()
                .writeInt(ChromePreferenceKeys.UI_THEME_SETTING, ThemeType.LIGHT);
        ColorUtils.setInNightModeForTesting(false);
        int generation = WebContentsDarkModeController.getSettingsGeneration();
        Assert.assertTrue(
                WebContentsDarkModeController.toggleNightModeFromMenu(mMockContext, mMockProfile));
        Assert.assertEquals(ThemeType.DARK, NightModeUtils.getThemeSetting());
        Assert.assertTrue(mIsGlobalSettingsEnabled);
        Assert.assertEquals(generation + 1, WebContentsDarkModeController.getSettingsGeneration());

        // Simulate the newly themed activity after recreation.
        ColorUtils.setInNightModeForTesting(true);
        mIsAutoDarkEnabledForUrlContentSettingValue = ContentSetting.ALLOW;
        assertEnabledState(mMockGurl, true);
        mIsAutoDarkEnabledForUrlContentSettingValue = ContentSetting.BLOCK;
        assertEnabledState(mMockGurl, false);
        Assert.assertTrue(
                WebContentsDarkModeController.toggleNightModeFromMenu(mMockContext, mMockProfile));
        Assert.assertEquals(ThemeType.LIGHT, NightModeUtils.getThemeSetting());
        Assert.assertFalse(mIsGlobalSettingsEnabled);
        Assert.assertEquals(generation + 2, WebContentsDarkModeController.getSettingsGeneration());
    }

    @Test
    @Config(sdk = {24, 25})
    public void menuPreservesAutomaticDarkeningForSystemNightMode() {
        allowNightModeChanges();
        SystemNightModeMonitor monitor = Mockito.mock(SystemNightModeMonitor.class);
        SystemNightModeMonitor.setInstanceForTesting(monitor);
        ChromeSharedPreferences.getInstance()
                .writeInt(ChromePreferenceKeys.UI_THEME_SETTING, ThemeType.SYSTEM_DEFAULT);
        mIsGlobalSettingsEnabled = true;
        ColorUtils.setInNightModeForTesting(false);
        WebContentsDarkModeController.toggleNightModeFromMenu(mMockContext, mMockProfile);
        ColorUtils.setInNightModeForTesting(true);
        WebContentsDarkModeController.toggleNightModeFromMenu(mMockContext, mMockProfile);
        Assert.assertEquals(ThemeType.SYSTEM_DEFAULT, NightModeUtils.getThemeSetting());
        Assert.assertTrue(mIsGlobalSettingsEnabled);
        ColorUtils.setInNightModeForTesting(false);
        assertEnabledState(GURL.emptyGURL(), false);
    }

    @Test
    @Config(sdk = {24, 25})
    public void menuOffStillWorksIfSystemWentDark() {
        allowNightModeChanges();
        SystemNightModeMonitor monitor = Mockito.mock(SystemNightModeMonitor.class);
        SystemNightModeMonitor.setInstanceForTesting(monitor);
        mIsGlobalSettingsEnabled = true;
        ColorUtils.setInNightModeForTesting(false);
        WebContentsDarkModeController.toggleNightModeFromMenu(mMockContext, mMockProfile);
        Mockito.when(monitor.isSystemNightModeOn()).thenReturn(true);
        ColorUtils.setInNightModeForTesting(true);
        WebContentsDarkModeController.toggleNightModeFromMenu(mMockContext, mMockProfile);
        Assert.assertEquals(ThemeType.SYSTEM_DEFAULT, NightModeUtils.getThemeSetting());
        Assert.assertFalse(mIsGlobalSettingsEnabled);
    }

    @Test
    @Config(sdk = {24, 25})
    public void menuDoesNotChangeManagedSettings() {
        int theme = NightModeUtils.getThemeSetting();
        int generation = WebContentsDarkModeController.getSettingsGeneration();
        Assert.assertFalse(
                WebContentsDarkModeController.toggleNightModeFromMenu(mMockContext, mMockProfile));
        Assert.assertEquals(theme, NightModeUtils.getThemeSetting());
        Assert.assertFalse(mIsGlobalSettingsEnabled);
        Assert.assertEquals(generation, WebContentsDarkModeController.getSettingsGeneration());
    }

    @Test
    public void testFeatureEnabled() {
        ColorUtils.setInNightModeForTesting(true);
        mIsGlobalSettingsEnabled = true;
        Assert.assertTrue(
                "Feature should be enabled, if both global settings and night mode enabled.",
                WebContentsDarkModeController.isFeatureEnabled(mMockContext, mMockProfile));
        assertEnabledState(GURL.emptyGURL(), true);
    }

    @Test
    public void testFeatureEnabled_LightMode() {
        ColorUtils.setInNightModeForTesting(false);
        mIsGlobalSettingsEnabled = true;
        Assert.assertFalse(
                "Feature should be disabled when not in night mode.",
                WebContentsDarkModeController.isFeatureEnabled(mMockContext, mMockProfile));
        assertEnabledState(GURL.emptyGURL(), false);
    }

    @Test
    public void testFeatureEnabled_NoUserSettings() {
        ColorUtils.setInNightModeForTesting(true);
        mIsGlobalSettingsEnabled = false;
        Assert.assertFalse(
                "Feature should be disabled when global settings disabled.",
                WebContentsDarkModeController.isFeatureEnabled(mMockContext, mMockProfile));
        assertEnabledState(GURL.emptyGURL(), false);
    }

    private void doTestSetAutoDarkGlobalSettingsEnabled(boolean enabled) {
        WebContentsDarkModeController.setGlobalUserSettings(mMockProfile, enabled);
        Assert.assertEquals(
                "Auto dark settings state incorrect.",
                enabled,
                WebContentsDarkModeController.isGlobalUserSettingsEnabled(mMockProfile));
        assertAutoDarkModeChangeSourceRecorded(
                AutoDarkSettingsChangeSource.THEME_SETTINGS, enabled, 1);
        assertAutoDarkModeChangeSourceRecorded(
                AutoDarkSettingsChangeSource.SITE_SETTINGS_GLOBAL, enabled, 0);
    }

    @Test
    public void testGlobalSettingsEnabled() {
        doTestSetAutoDarkGlobalSettingsEnabled(true);
    }

    @Test
    public void testGlobalSettingsDisabled() {
        doTestSetAutoDarkGlobalSettingsEnabled(false);
    }

    private void doTestSetAutoDarkForUrl(boolean enableForUrl) {
        Mockito.doReturn(ContentSetting.ALLOW)
                .when(mMockWebsitePreferenceBridgeJni)
                .getDefaultContentSetting(
                        eq(mMockProfile), eq(ContentSettingsType.AUTO_DARK_WEB_CONTENT));

        WebContentsDarkModeController.setEnabledForUrl(mMockProfile, mMockGurl, enableForUrl);

        Assert.assertEquals(
                "Auto dark for URL is incorrect.",
                enableForUrl,
                WebContentsDarkModeController.isEnabledForUrl(mMockProfile, mMockGurl));
        assertAutoDarkModeChangeSourceRecorded(
                AutoDarkSettingsChangeSource.APP_MENU, enableForUrl, 1);
    }

    @Test
    public void testEnableForUrl_Enabled() {
        doTestSetAutoDarkForUrl(true);
    }

    @Test
    public void testEnableForUrl_Disabled() {
        doTestSetAutoDarkForUrl(false);
    }

    @Test
    public void testGetEnableStateForUrl_Enabled() {
        ColorUtils.setInNightModeForTesting(true);
        mIsGlobalSettingsEnabled = true;
        mIsAutoDarkEnabledForUrlContentSettingValue = ContentSetting.ALLOW;
        assertEnabledState(mMockGurl, true);
    }

    @Test
    public void testGetEnableStateForUrl_Disabled() {
        ColorUtils.setInNightModeForTesting(true);
        mIsGlobalSettingsEnabled = true;
        mIsAutoDarkEnabledForUrlContentSettingValue = ContentSetting.BLOCK;
        assertEnabledState(mMockGurl, false);
    }

    private void assertAutoDarkModeChangeSourceRecorded(
            @AutoDarkSettingsChangeSource int source, boolean enabled, int expectedCounts) {
        String histogramName =
                "Android.DarkTheme.AutoDarkMode.SettingsChangeSource."
                        + (enabled ? "Enabled" : "Disabled");
        int actualCount = RecordHistogram.getHistogramValueCountForTesting(histogramName, source);
        Assert.assertEquals(
                "Histogram <"
                        + histogramName
                        + "> for sample <"
                        + source
                        + "> is not recorded correctly.",
                expectedCounts,
                actualCount);
    }

    private void assertEnabledState(GURL url, boolean expectedEnabledState) {
        boolean actualEnabledState =
                WebContentsDarkModeController.getEnabledState(mMockProfile, mMockContext, url);
        Assert.assertEquals(
                "AutoDarkModeEnabledState does not match.",
                expectedEnabledState,
                actualEnabledState);
    }
}
