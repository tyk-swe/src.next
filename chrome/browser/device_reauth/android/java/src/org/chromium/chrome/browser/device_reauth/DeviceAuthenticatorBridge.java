// Copyright 2020 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.device_reauth;

import android.app.Activity;
import android.os.Build;

import androidx.fragment.app.FragmentActivity;

import org.jni_zero.CalledByNative;
import org.jni_zero.NativeMethods;

import org.chromium.base.ContextUtils;
import org.chromium.build.annotations.NullMarked;
import org.chromium.build.annotations.Nullable;
import org.chromium.chrome.browser.flags.ChromeFeatureList;
import org.chromium.ui.base.WindowAndroid;

@NullMarked
class DeviceAuthenticatorBridge implements DeviceAuthenticatorController.Delegate {
    private long mNativeDeviceAuthenticator;
    private @Nullable DeviceAuthenticatorController mController;

    private DeviceAuthenticatorBridge(
            long nativeDeviceAuthenticator, @Nullable FragmentActivity activity) {
        mNativeDeviceAuthenticator = nativeDeviceAuthenticator;
        // The platform implementation calls BiometricPrompt APIs added in Q. A feature
        // override must never select it on Nougat.
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q
                || ChromeFeatureList.isEnabled(ChromeFeatureList.DEVICE_AUTHENTICATOR_ANDROIDX)) {
            if (activity == null) return;
            mController = new AndroidxDeviceAuthenticatorControllerImpl(activity, this);
        } else {
            mController =
                    new DeviceAuthenticatorControllerImpl(
                            ContextUtils.getApplicationContext(), this);
        }
    }

    @CalledByNative
    private static DeviceAuthenticatorBridge createForWindow(
            long nativeDeviceAuthenticator, @Nullable WindowAndroid window) {
        Activity activity = window == null ? null : window.getActivity().get();
        return new DeviceAuthenticatorBridge(
                nativeDeviceAuthenticator,
                activity instanceof FragmentActivity host ? host : null);
    }

    @CalledByNative
    private static DeviceAuthenticatorBridge createForActivity(
            long nativeDeviceAuthenticator, FragmentActivity activity) {
        return new DeviceAuthenticatorBridge(nativeDeviceAuthenticator, activity);
    }

    @CalledByNative
    @BiometricsAvailability
    int canAuthenticateWithBiometric() {
        if (mController == null) return BiometricsAvailability.OTHER_ERROR;

        return mController.canAuthenticateWithBiometric();
    }

    /**
     * A general method to check whether we can authenticate either via biometrics or screen lock.
     *
     * <p>True, if either biometrics are enrolled or screen lock is setup, false otherwise.
     */
    @CalledByNative
    boolean canAuthenticateWithBiometricOrScreenLock() {
        if (mController == null) return false;

        return mController.canAuthenticateWithBiometricOrScreenLock();
    }

    @CalledByNative
    void authenticate() {
        if (mController == null) {
            onAuthenticationCompleted(DeviceAuthUIResult.FAILED);
            return;
        }
        mController.authenticate();
    }

    @Override
    public void onAuthenticationCompleted(@DeviceAuthUIResult int result) {
        if (mNativeDeviceAuthenticator != 0) {
            DeviceAuthenticatorBridgeJni.get()
                    .onAuthenticationCompleted(mNativeDeviceAuthenticator, result);
        }
    }

    @CalledByNative
    void destroy() {
        mNativeDeviceAuthenticator = 0;
        cancel();
    }

    @CalledByNative
    void cancel() {
        if (mController == null) return;
        mController.cancel();
    }

    @NativeMethods
    interface Natives {
        void onAuthenticationCompleted(long nativeDeviceAuthenticatorBridgeImpl, int result);
    }
}
