// Copyright 2025 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.ui.browser_window;

import org.chromium.base.DeviceInfo;
import org.chromium.build.BuildConfig;
import org.chromium.build.annotations.NullMarked;
import org.chromium.build.annotations.Nullable;

/** Factory for creating {@link ChromeAndroidTaskTracker}. */
@NullMarked
public final class ChromeAndroidTaskTrackerFactory {

    private ChromeAndroidTaskTrackerFactory() {}

    /**
     * Obtains the singleton instance of {@link ChromeAndroidTaskTracker}.
     */
    @Nullable
    public static ChromeAndroidTaskTracker getInstance() {
        // An extension action needs a ChromeAndroidTask even on phones. Do
        // not force DeviceInfo.isDesktop(), which changes unrelated UI.
        if (!BuildConfig.IS_DESKTOP_ANDROID && !DeviceInfo.isDesktop()) return null;

        return ChromeAndroidTaskTrackerImpl.getInstance();
    }
}
