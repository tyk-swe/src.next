// Copyright 2027 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

import android.content.Context;
import android.content.Intent;
import android.content.pm.ShortcutInfo;
import android.content.pm.ShortcutManager;
import android.os.Build;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.ArgumentCaptor;
import org.robolectric.Robolectric;
import org.robolectric.annotation.Config;

import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.chrome.browser.incognito.IncognitoUtils;
import org.chromium.chrome.browser.preferences.ChromePreferenceKeys;
import org.chromium.chrome.browser.preferences.ChromeSharedPreferences;
import org.chromium.chrome.browser.profiles.Profile;

import java.util.List;

/** Launcher integration is optional on Nougat, including when the user's profile is locked. */
@RunWith(BaseRobolectricTestRunner.class)
@Config(sdk = {Build.VERSION_CODES.N, Build.VERSION_CODES.N_MR1})
public class LauncherShortcutActivityTest {
    private static Context createContext() {
        Context context = mock(Context.class);
        when(context.getPackageName()).thenReturn("com.xobrowser.browser");
        when(context.getString(anyInt())).thenReturn("New incognito tab");
        IncognitoUtils.setEnabledForTesting(true);
        IncognitoUtils.setShouldOpenIncognitoAsWindowForTesting(false);
        return context;
    }

    private static boolean isShortcutAdded() {
        return ChromeSharedPreferences.getInstance()
                .readBoolean(ChromePreferenceKeys.INCOGNITO_SHORTCUT_ADDED, false);
    }

    @Test
    public void missingActionFinishesWithoutLaunching() {
        try (var controller =
                Robolectric.buildActivity(LauncherShortcutActivity.class, new Intent())) {
            assertTrue(controller.create().get().isFinishing());
        }
    }

    @Test
    @Config(sdk = Build.VERSION_CODES.N)
    public void androidSevenDoesNotAccessShortcutService() {
        Context context = mock(Context.class);
        LauncherShortcutActivity.updateIncognitoShortcut(context, mock(Profile.class));
        LauncherShortcutActivity.reportNewTabShortcutUsed(context, false);
        verifyNoInteractions(context);
    }

    @Test
    @Config(sdk = Build.VERSION_CODES.N_MR1)
    public void missingServiceLeavesPublicationPending() {
        Context context = createContext();
        LauncherShortcutActivity.updateIncognitoShortcut(context, mock(Profile.class));
        LauncherShortcutActivity.reportNewTabShortcutUsed(context, false);
        assertFalse(isShortcutAdded());
    }

    @Test
    @Config(sdk = Build.VERSION_CODES.N_MR1)
    public void failedPublicationAndRemovalCanRetry() {
        Context context = createContext();
        Profile profile = mock(Profile.class);
        ShortcutManager manager = mock(ShortcutManager.class);
        when(context.getSystemService(ShortcutManager.class)).thenReturn(manager);
        when(manager.addDynamicShortcuts(anyList()))
                .thenThrow(new IllegalArgumentException("shortcut limit"))
                .thenReturn(false)
                .thenReturn(true);

        LauncherShortcutActivity.updateIncognitoShortcut(context, profile);
        assertFalse(isShortcutAdded());
        LauncherShortcutActivity.updateIncognitoShortcut(context, profile);
        assertFalse(isShortcutAdded());
        LauncherShortcutActivity.updateIncognitoShortcut(context, profile);
        assertTrue(isShortcutAdded());
        ArgumentCaptor<List<ShortcutInfo>> shortcuts = ArgumentCaptor.captor();
        verify(manager, times(3)).addDynamicShortcuts(shortcuts.capture());
        assertEquals(1, shortcuts.getValue().size());
        ShortcutInfo shortcut = shortcuts.getValue().get(0);
        assertEquals(LauncherShortcutActivity.DYNAMIC_OPEN_NEW_INCOGNITO_TAB_ID, shortcut.getId());
        assertEquals(
                LauncherShortcutActivity.ACTION_OPEN_NEW_INCOGNITO_TAB,
                shortcut.getIntent().getAction());

        IncognitoUtils.setEnabledForTesting(false);
        doThrow(new IllegalStateException("locked"))
                .doNothing()
                .when(manager)
                .removeDynamicShortcuts(anyList());
        LauncherShortcutActivity.updateIncognitoShortcut(context, profile);
        assertTrue(isShortcutAdded());
        LauncherShortcutActivity.updateIncognitoShortcut(context, profile);
        assertFalse(isShortcutAdded());
    }

    @Test
    @Config(sdk = Build.VERSION_CODES.N_MR1)
    public void menuReportingSurvivesServiceFailures() {
        Context context = createContext();
        ShortcutManager manager = mock(ShortcutManager.class);
        when(context.getSystemService(ShortcutManager.class))
                .thenThrow(new SecurityException("unavailable"))
                .thenReturn(manager);
        doThrow(new IllegalStateException("locked"))
                .when(manager)
                .reportShortcutUsed("new-incognito-tab-shortcut");
        LauncherShortcutActivity.reportNewTabShortcutUsed(context, false);
        LauncherShortcutActivity.reportNewTabShortcutUsed(context, true);
        LauncherShortcutActivity.reportNewTabShortcutUsed(context, false);
        verify(manager).reportShortcutUsed("new-incognito-tab-shortcut");
        verify(manager).reportShortcutUsed("new-tab-shortcut");
    }
}
