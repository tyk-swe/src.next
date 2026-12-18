// Copyright 2026 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.tabmodel;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertSame;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

import android.app.Activity;
import android.os.Build;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.annotation.Config;

import org.chromium.base.SysUtils;
import org.chromium.base.UserDataHost;
import org.chromium.base.supplier.OneshotSupplierImpl;
import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.chrome.browser.tab.Tab;
import org.chromium.chrome.browser.tab.TabCreationState;
import org.chromium.chrome.browser.tab.TabLaunchType;
import org.chromium.chrome.browser.tab.TabState;
import org.chromium.ui.base.WindowAndroid;
import org.chromium.url.GURL;

/** Covers background navigation and reparenting during activity recreation. */
@RunWith(BaseRobolectricTestRunner.class)
@Config(sdk = {Build.VERSION_CODES.N, Build.VERSION_CODES.N_MR1, Build.VERSION_CODES.Q})
public class ChromeTabCreatorUnitTest {
    private static final int ID = 12;
    private final Tab mTab = mock(Tab.class);
    private final TabModel mModel = mock(TabModel.class);
    private ChromeTabCreator mCreator;

    @Before
    public void setUp() {
        AsyncTabParamsManager params = mock(AsyncTabParamsManager.class);
        when(params.remove(ID)).thenReturn(new TabReparentingParams(mTab, null));
        when(mTab.getUserDataHost()).thenReturn(new UserDataHost());
        when(mTab.getUrl()).thenReturn(new GURL("https://example.test/article"));
        mCreator =
                new ChromeTabCreator(
                        mock(Activity.class),
                        mock(WindowAndroid.class),
                        () -> null,
                        new OneshotSupplierImpl<>(),
                        /* incognito= */ false,
                        params,
                        () -> null,
                        () -> null);
        mCreator.setTabModel(mModel);
        mCreator.setTabModelOrderController(mock(TabModelOrderController.class));
    }

    @Test
    public void smallNougatPhonesDeferBackgroundWebLinks() {
        SysUtils.setAmountOfPhysicalMemoryKbForTesting(2 * 1024 * 1024);
        boolean nougat = Build.VERSION.SDK_INT <= Build.VERSION_CODES.N_MR1;
        assertEquals(
                nougat,
                ChromeTabCreator.shouldDeferBackgroundLink(
                        TabLaunchType.FROM_LONGPRESS_BACKGROUND, mTab.getUrl(), 4));
        assertEquals(
                nougat,
                ChromeTabCreator.shouldDeferBackgroundLink(
                        TabLaunchType.FROM_LONGPRESS_BACKGROUND_IN_GROUP,
                        new GURL("http://example.test"),
                        1));
    }

    @Test
    public void largerPhonesAndUnknownMemoryKeepTheExistingPolicy() {
        int type = TabLaunchType.FROM_LONGPRESS_BACKGROUND;
        SysUtils.setAmountOfPhysicalMemoryKbForTesting(2 * 1024 * 1024);
        assertFalse(ChromeTabCreator.shouldDeferBackgroundLink(type, mTab.getUrl(), 5));
        assertFalse(ChromeTabCreator.shouldDeferBackgroundLink(type, mTab.getUrl(), 0));
        SysUtils.setAmountOfPhysicalMemoryKbForTesting(2 * 1024 * 1024 + 1);
        assertFalse(ChromeTabCreator.shouldDeferBackgroundLink(type, mTab.getUrl(), 4));
        SysUtils.setAmountOfPhysicalMemoryKbForTesting(0);
        assertFalse(ChromeTabCreator.shouldDeferBackgroundLink(type, mTab.getUrl(), 4));
    }

    @Test
    public void localAndForegroundLinksKeepTheExistingPolicy() {
        SysUtils.setAmountOfPhysicalMemoryKbForTesting(2 * 1024 * 1024);
        assertFalse(
                ChromeTabCreator.shouldDeferBackgroundLink(
                        TabLaunchType.FROM_LONGPRESS_FOREGROUND, mTab.getUrl(), 4));
        assertFalse(
                ChromeTabCreator.shouldDeferBackgroundLink(
                        TabLaunchType.FROM_LONGPRESS_BACKGROUND,
                        new GURL("file:///test/photo.jpg"),
                        4));
    }

    private void reattach() {
        assertSame(mTab, mCreator.createFrozenTab(mock(TabState.class), ID, 0));
        verify(mModel).addTab(
                mTab, 0, TabLaunchType.FROM_RESTORE, TabCreationState.LIVE_IN_BACKGROUND);
    }

    @Test
    public void hiddenTabWaitsForSelection() {
        when(mTab.isHidden()).thenReturn(true);
        when(mTab.needsReload()).thenReturn(true);
        reattach();
        verify(mTab, never()).reload();
        verify(mTab, never()).reloadIgnoringCache();
    }

    @Test
    public void visibleTabReloadsWhenNeeded() {
        when(mTab.needsReload()).thenReturn(true);
        reattach();
        verify(mTab).reload();
    }

    @Test
    public void currentTabKeepsItsDocument() {
        reattach();
        verify(mTab, never()).reload();
        verify(mTab, never()).reloadIgnoringCache();
    }

    @Test
    public void localFileKeepsTheExistingRefreshWorkaround() {
        when(mTab.getUrl()).thenReturn(new GURL("file:///test/photo.jpg"));
        reattach();
        verify(mTab).reloadIgnoringCache();
    }
}
