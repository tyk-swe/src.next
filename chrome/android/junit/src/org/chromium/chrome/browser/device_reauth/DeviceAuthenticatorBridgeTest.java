// Copyright 2027 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.device_reauth;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoMoreInteractions;
import static org.mockito.Mockito.when;

import android.app.Activity;

import androidx.fragment.app.FragmentActivity;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.annotation.Config;
import org.robolectric.util.ReflectionHelpers;
import org.robolectric.util.ReflectionHelpers.ClassParameter;

import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.ui.base.WindowAndroid;

import java.lang.ref.WeakReference;

/** Verifies the authentication host selection and failure callback on Android 7. */
@RunWith(BaseRobolectricTestRunner.class)
@Config(manifest = Config.NONE, sdk = {24, 25})
public class DeviceAuthenticatorBridgeTest {
    private static final long NATIVE_BRIDGE = 123L;

    private static DeviceAuthenticatorBridge create(WindowAndroid window) {
        return ReflectionHelpers.callStaticMethod(
                DeviceAuthenticatorBridge.class,
                "createForWindow",
                ClassParameter.from(long.class, NATIVE_BRIDGE),
                ClassParameter.from(WindowAndroid.class, window));
    }

    @Test
    public void usesAndroidxWithAFragmentHost() {
        FragmentActivity activity = mock(FragmentActivity.class);
        WindowAndroid window = mock(WindowAndroid.class);
        when(window.getActivity()).thenReturn(new WeakReference<Activity>(activity));
        DeviceAuthenticatorBridge bridge = create(window);
        verify(window).getActivity();
        Object controller = ReflectionHelpers.getField(bridge, "mController");
        assertTrue(controller instanceof AndroidxDeviceAuthenticatorControllerImpl);
        bridge.cancel();
        bridge.destroy();
    }

    @Test
    public void missingWindowFails() {
        verifyUnavailable(create(null));
    }

    @Test
    public void detachedWindowFails() {
        WindowAndroid window = mock(WindowAndroid.class);
        when(window.getActivity()).thenReturn(new WeakReference<Activity>(null));
        verifyUnavailable(create(window));
        verify(window).getActivity();
    }

    @Test
    public void nonFragmentActivityFails() {
        WindowAndroid window = mock(WindowAndroid.class);
        when(window.getActivity()).thenReturn(new WeakReference<>(mock(Activity.class)));
        verifyUnavailable(create(window));
        verify(window).getActivity();
    }

    private static void verifyUnavailable(DeviceAuthenticatorBridge bridge) {
        var natives = mock(DeviceAuthenticatorBridgeJni.class);
        DeviceAuthenticatorBridgeJni.setInstanceForTesting(natives);
        assertFalse(bridge.canAuthenticateWithBiometricOrScreenLock());
        assertEquals(BiometricsAvailability.OTHER_ERROR, bridge.canAuthenticateWithBiometric());
        bridge.authenticate();
        verify(natives).onAuthenticationCompleted(NATIVE_BRIDGE, DeviceAuthUIResult.FAILED);
        bridge.destroy();
        bridge.authenticate();
        verifyNoMoreInteractions(natives);
    }
}
