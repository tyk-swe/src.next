// Copyright 2023 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.omnibox.suggestions.action;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertNull;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

import android.content.ContextWrapper;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;

import org.junit.After;
import org.junit.Before;
import org.junit.Rule;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.MockitoJUnit;
import org.mockito.junit.MockitoRule;
import org.robolectric.annotation.Config;

import org.chromium.base.ContextUtils;
import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.components.omnibox.SuggestTemplateInfoProto.SuggestTemplateInfo;
import org.chromium.components.omnibox.action.OmniboxAction;
import org.chromium.components.omnibox.action.OmniboxActionFactoryJni;

import java.util.List;

/** Tests for {@link OmniboxActionFactoryImpl}. */
@RunWith(BaseRobolectricTestRunner.class)
@Config(manifest = Config.NONE)
public class OmniboxActionFactoryImplUnitTest {
    public @Rule MockitoRule mMockitoRule = MockitoJUnit.rule();
    private @Mock OmniboxActionFactoryJni mNatives;
    private @Mock PackageManager mPackageManager;

    @Before
    public void setUp() {
        OmniboxActionFactoryJni.setInstanceForTesting(mNatives);
        OmniboxActionFactoryImpl.get().resetDialerAvailability();
    }

    @After
    public void tearDown() {
        OmniboxActionFactoryImpl.get().resetDialerAvailability();
        verifyNoMoreInteractions(mNatives);
    }

    @Test
    public void factoryIsCreatedOnlyOnce() {
        var factory1 = OmniboxActionFactoryImpl.get();
        var factory2 = OmniboxActionFactoryImpl.get();

        assertEquals(factory1, factory2);
    }

    @Test
    public void nativeInitializationPassesInstance() {
        var factory = OmniboxActionFactoryImpl.get();

        factory.initNativeFactory();
        verify(mNatives, times(1)).setFactory(factory);
    }

    @Test
    public void nativeDestructionClearsInstance() {
        var factory = OmniboxActionFactoryImpl.get();

        factory.destroyNativeFactory();
        verify(mNatives, times(1)).setFactory(null);
    }

    @Test
    public void omniboxPedalsDowncasting() {
        // The underlying code will throw if instance is not valid.
        // Checking for null in case that changes.
        assertNotNull(
                OmniboxPedal.from(
                        OmniboxActionFactoryImpl.get()
                                .buildOmniboxPedal(0, "hint", "accessibility", 1)));
    }

    @Test
    public void omniboxActionInSuggestDowncasting() {
        // The underlying code will throw if instance is not valid.
        // Checking for null in case that changes.
        assertNotNull(
                OmniboxActionInSuggest.from(
                        OmniboxActionFactoryImpl.get()
                                .buildActionInSuggest(
                                        0,
                                        "hint",
                                        "accessibility",
                                        1,
                                        "url",
                                        /* tabId= */ 0,
                                        /* showAsActionButton= */ false)));
    }

    private void useMockPackageManager() {
        ContextUtils.initApplicationContextForTests(
                new ContextWrapper(ContextUtils.getApplicationContext()) {
                    @Override
                    public PackageManager getPackageManager() {
                        return mPackageManager;
                    }
                });
    }

    private OmniboxAction buildAction(int type) {
        return OmniboxActionFactoryImpl.get()
                .buildActionInSuggest(
                        0, "hint", "accessibility", type, "url", 0, /* showAsActionButton= */ false);
    }

    @Test
    public void dialerLookupIsLazyAndRefreshesOnCoordinatorChange() {
        useMockPackageManager();
        var factory = OmniboxActionFactoryImpl.get();
        when(mPackageManager.queryIntentActivities(any(Intent.class), eq(0)))
                .thenReturn(List.of(new ResolveInfo()))
                .thenReturn(List.of())
                .thenReturn(List.of(new ResolveInfo()));

        factory.resetDialerAvailability();
        assertNotNull(buildAction(SuggestTemplateInfo.TemplateAction.ActionType.DIRECTIONS_VALUE));
        verify(mPackageManager, never()).queryIntentActivities(any(Intent.class), eq(0));

        int call = SuggestTemplateInfo.TemplateAction.ActionType.CALL_VALUE;
        assertNotNull(buildAction(call));
        assertNotNull(buildAction(call));
        var intent = ArgumentCaptor.forClass(Intent.class);
        verify(mPackageManager).queryIntentActivities(intent.capture(), eq(0));
        assertEquals(Intent.ACTION_DIAL, intent.getValue().getAction());

        factory.resetDialerAvailability();
        assertNull(buildAction(call));
        assertNull(buildAction(call));
        verify(mPackageManager, times(2)).queryIntentActivities(any(Intent.class), eq(0));

        factory.resetDialerAvailability();
        assertNotNull(buildAction(call));
        verify(mPackageManager, times(3)).queryIntentActivities(any(Intent.class), eq(0));
    }

    @Test
    public void restrictedPackageManagerOnlyHidesCallActions() {
        useMockPackageManager();
        when(mPackageManager.queryIntentActivities(any(Intent.class), eq(0)))
                .thenThrow(new SecurityException("restricted"));
        assertNull(buildAction(SuggestTemplateInfo.TemplateAction.ActionType.CALL_VALUE));
        assertNull(buildAction(SuggestTemplateInfo.TemplateAction.ActionType.CALL_VALUE));
        assertNotNull(buildAction(SuggestTemplateInfo.TemplateAction.ActionType.DIRECTIONS_VALUE));
        verify(mPackageManager).queryIntentActivities(any(Intent.class), eq(0));
    }
}
