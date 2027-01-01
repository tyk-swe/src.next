// Copyright 2027 The XoBrowser Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.components.browser_ui.widget;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;

import android.content.Context;
import android.graphics.Rect;
import android.os.Build;
import android.util.AttributeSet;
import android.view.View;
import android.view.ViewGroup;

import androidx.test.core.app.ApplicationProvider;

import org.junit.Before;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.annotation.Config;

import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.ui.resources.dynamics.ViewResourceAdapter;

/** Checks invalidation of the bitmaps used by the browser controls. */
@RunWith(BaseRobolectricTestRunner.class)
@Config(manifest = Config.NONE, sdk = {Build.VERSION_CODES.N, Build.VERSION_CODES.N_MR1})
@SuppressWarnings("deprecation")
public class ViewResourceLayoutUnitTest {
    private static final int WIDTH = 480;
    private static final int HEIGHT = 84;
    private boolean mReady = true;
    private ViewResourceFrameLayout mFrame;
    private ViewResourceCoordinatorLayout mCoordinator;

    @Before
    public void setUp() {
        Context context = ApplicationProvider.getApplicationContext();
        AttributeSet attrs = Robolectric.buildAttributeSet().build();
        mFrame =
                new ViewResourceFrameLayout(context, attrs) {
                    @Override
                    protected boolean isReadyForCapture() {
                        return mReady;
                    }
                };
        mCoordinator =
                new ViewResourceCoordinatorLayout(context, attrs) {
                    @Override
                    protected boolean isReadyForCapture() {
                        return mReady;
                    }
                };
        mFrame.onFinishInflate();
        mCoordinator.onFinishInflate();
        mFrame.layout(0, 0, WIDTH, HEIGHT);
        mCoordinator.layout(0, 0, WIDTH, HEIGHT);
        mFrame.getResourceAdapter().getDirtyRect().setEmpty();
        mCoordinator.getResourceAdapter().getDirtyRect().setEmpty();
    }

    private static void checkChildDamage(ViewGroup layout, ViewResourceAdapter adapter) {
        // The child may move back into view before capture, even when the damage reported
        // by Android was partially or entirely clipped by an intermediate parent.
        Rect whole = new Rect(0, 0, WIDTH, HEIGHT);
        layout.invalidateChildInParent(new int[] {7, 3}, new Rect(1, 1, 8, 4));
        assertEquals(whole, adapter.getDirtyRect());
        adapter.getDirtyRect().setEmpty();
        layout.invalidateChildInParent(new int[] {WIDTH, HEIGHT}, new Rect());
        assertEquals(whole, adapter.getDirtyRect());
    }

    @Test
    public void nougatRefreshesWholeResourceWithoutResizing() {
        checkChildDamage(mFrame, mFrame.getResourceAdapter());
        checkChildDamage(mCoordinator, mCoordinator.getResourceAdapter());
    }

    @Test
    public void nougatRespectsCaptureSuppression() {
        mReady = false;
        mFrame.invalidateChildInParent(new int[2], new Rect(0, 0, 10, 10));
        mCoordinator.invalidateChildInParent(new int[2], new Rect(0, 0, 10, 10));
        assertTrue(mFrame.getResourceAdapter().getDirtyRect().isEmpty());
        assertTrue(mCoordinator.getResourceAdapter().getDirtyRect().isEmpty());
    }

    @Test
    @Config(sdk = Build.VERSION_CODES.O)
    public void oreoUsesOnlyDescendantCallback() {
        mFrame.invalidateChildInParent(new int[2], new Rect(0, 0, 10, 10));
        mCoordinator.invalidateChildInParent(new int[2], new Rect(0, 0, 10, 10));
        assertTrue(mFrame.getResourceAdapter().getDirtyRect().isEmpty());
        assertTrue(mCoordinator.getResourceAdapter().getDirtyRect().isEmpty());

        View child = new View(mFrame.getContext());
        child.layout(10, 20, 30, 40);
        mFrame.onDescendantInvalidated(child, child);
        mCoordinator.onDescendantInvalidated(child, child);
        Rect expected = new Rect(10, 20, 30, 40);
        assertEquals(expected, mFrame.getResourceAdapter().getDirtyRect());
        assertEquals(expected, mCoordinator.getResourceAdapter().getDirtyRect());
    }
}
