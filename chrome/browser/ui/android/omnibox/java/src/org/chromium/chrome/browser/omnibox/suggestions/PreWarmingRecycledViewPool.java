// Copyright 2023 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.omnibox.suggestions;

import android.content.Context;
import android.os.Handler;
import android.widget.FrameLayout;

import androidx.annotation.VisibleForTesting;
import androidx.recyclerview.widget.RecyclerView.RecycledViewPool;
import androidx.recyclerview.widget.RecyclerView.ViewHolder;

import org.chromium.base.SysUtils;
import org.chromium.base.TraceEvent;
import org.chromium.build.annotations.NullMarked;
import org.chromium.build.annotations.Nullable;
import org.chromium.chrome.browser.omnibox.OmniboxMetrics;
import org.chromium.components.omnibox.OmniboxFeatures;
import org.chromium.components.omnibox.suggestions.OmniboxSuggestionUiType;

import java.util.ArrayList;
import java.util.List;

/**
 * RecyclerView pool that:
 *
 * <ul>
 *   <li>Pre-creates a hardcoded set of ViewHolders.
 *   <li>Records the performance of the view recycling mechanism.
 * </ul>
 */
@NullMarked
public class PreWarmingRecycledViewPool extends RecycledViewPool {
    private static final long STEP_MILLIS = 50;

    // Six common rows plus the leading edit, tile and entity rows cover a compact phone
    // screen. The recycler can still create every type and count on demand.
    private static final int[] COMPACT_WARMUP_ORDER = {
        OmniboxSuggestionUiType.DEFAULT,
        OmniboxSuggestionUiType.EDIT_URL_SUGGESTION,
        OmniboxSuggestionUiType.DEFAULT,
        OmniboxSuggestionUiType.TILE_NAVSUGGEST,
        OmniboxSuggestionUiType.DEFAULT,
        OmniboxSuggestionUiType.ENTITY_SUGGESTION,
        OmniboxSuggestionUiType.DEFAULT,
        OmniboxSuggestionUiType.DEFAULT,
        OmniboxSuggestionUiType.DEFAULT
    };

    private static class ViewTypeAndCount {
        public final int viewType;
        public final int count;

        public ViewTypeAndCount(int viewType, int count) {
            this.viewType = viewType;
            assert count > 0;
            this.count = count;
        }
    }

    private static final ViewTypeAndCount[] VIEWS_TO_CREATE =
            new ViewTypeAndCount[] {
                new ViewTypeAndCount(OmniboxSuggestionUiType.EDIT_URL_SUGGESTION, 1),
                new ViewTypeAndCount(OmniboxSuggestionUiType.TILE_NAVSUGGEST, 1),
                new ViewTypeAndCount(OmniboxSuggestionUiType.HEADER, 1),
                new ViewTypeAndCount(OmniboxSuggestionUiType.CLIPBOARD_SUGGESTION, 1),
                new ViewTypeAndCount(OmniboxSuggestionUiType.DEFAULT, 15),
                new ViewTypeAndCount(OmniboxSuggestionUiType.ENTITY_SUGGESTION, 3)
            };

    private @Nullable OmniboxSuggestionsDropdownAdapter mAdapter;
    private final @Nullable Handler mHandler;
    private final FrameLayout mPlaceholderParent;
    private boolean mStopCreatingViews;
    private boolean mCompactWarmupStarted;
    private final List<ViewHolder> mPrewarmedViews = new ArrayList<>(22);

    PreWarmingRecycledViewPool(
            @Nullable OmniboxSuggestionsDropdownAdapter adapter, Context context) {
        mAdapter = adapter;
        mHandler =
                OmniboxFeatures.sAsyncViewInflation.isEnabled()
                        // If AsyncViewInflation is enabled, we use AsyncViewStub to handle
                        // asynchrony and we
                        // don't need to do it ourselves.
                        ? null
                        // Otherwise, we handle asynchrony.
                        : new Handler();
        mPlaceholderParent = new FrameLayout(context);
        // The list below should include suggestions defined in OmniboxSuggestionUiType
        // and specify the maximum anticipated volume of suggestions of each type.
        // For readability reasons, keep the order of this list same as the order of
        // the types defined in OmniboxSuggestionUiType.
        setMaxRecycledViews(OmniboxSuggestionUiType.DEFAULT, 20);
        setMaxRecycledViews(OmniboxSuggestionUiType.EDIT_URL_SUGGESTION, 1);
        setMaxRecycledViews(OmniboxSuggestionUiType.ANSWER_SUGGESTION, 1);
        setMaxRecycledViews(OmniboxSuggestionUiType.ENTITY_SUGGESTION, 8);

        setMaxRecycledViews(OmniboxSuggestionUiType.TAIL_SUGGESTION, 15);
        setMaxRecycledViews(OmniboxSuggestionUiType.CLIPBOARD_SUGGESTION, 1);
        setMaxRecycledViews(OmniboxSuggestionUiType.HEADER, 4);
        setMaxRecycledViews(OmniboxSuggestionUiType.TILE_NAVSUGGEST, 1);
        setMaxRecycledViews(OmniboxSuggestionUiType.GROUP_SEPARATOR, 1);
    }

    public void destroy() {
        stopCreatingViews();
        mAdapter = null;
    }

    public void onNativeInitialized() {
        if (OmniboxFeatures.shouldPreWarmRecyclerViewPool()) {
            startCreatingViews();
        }
    }

    /** Starts speculative creation. Leave the async inflater's synchronous path unchanged. */
    public void startCreatingViews() {
        startCreatingViews(mHandler == null ? 0 : Runtime.getRuntime().availableProcessors());
    }

    @VisibleForTesting
    void startCreatingViews(int processorCount) {
        if (mStopCreatingViews || mCompactWarmupStarted || mAdapter == null) return;
        if (mHandler != null && SysUtils.isLowResourceNougatDevice(processorCount)) {
            mCompactWarmupStarted = true;
            scheduleCompactWarmup(mHandler);
            return;
        }

        for (var viewTypeAndCount : VIEWS_TO_CREATE) {
            for (int index = 0; index < viewTypeAndCount.count; ++index) {
                Runnable createViewRunnable = () -> createViewHolder(viewTypeAndCount.viewType);
                final long delay = STEP_MILLIS * (index + 1);
                if (mHandler != null) {
                    mHandler.postDelayed(createViewRunnable, delay);
                } else {
                    createViewRunnable.run();
                }
            }
        }

        // Synchronously apply all views.
        if (mHandler == null) {
            putViewsIntoPool();
        }
    }

    private void scheduleCompactWarmup(Handler handler) {
        // Schedule the next inflation only after the current one finishes. If the UI thread
        // is busy during startup, overdue tasks cannot all run in the same frame.
        Runnable step =
                new Runnable() {
                    private int mNext;

                    @Override
                    public void run() {
                        if (mStopCreatingViews) return;
                        createViewHolder(COMPACT_WARMUP_ORDER[mNext++]);
                        if (!mStopCreatingViews && mNext < COMPACT_WARMUP_ORDER.length) {
                            handler.postDelayed(this, STEP_MILLIS);
                        }
                    }
                };
        handler.postDelayed(step, STEP_MILLIS);
    }

    /**
     * Stops the task posted by {@link #startCreatingViews()} from creating any more views and
     * removes it from the handler. Places any pre-created views into the pool.
     */
    @VisibleForTesting
    void stopCreatingViews() {
        if (mStopCreatingViews) return;
        mStopCreatingViews = true;
        if (mHandler != null) mHandler.removeCallbacksAndMessages(null);
        putViewsIntoPool();
    }

    private void createViewHolder(@OmniboxSuggestionUiType int viewType) {
        if (mAdapter == null || mStopCreatingViews) return;
        try (TraceEvent t = TraceEvent.scoped("PreWarmingRecycledViewPool.createNextViewHolder")) {
            ViewHolder holder = mAdapter.createViewHolder(mPlaceholderParent, viewType);
            if (mCompactWarmupStarted) {
                // This path runs on the UI thread. Recycle each row now so the first tap
                // does not have to transfer an entire batch of views into the pool.
                putRecycledView(holder);
            } else {
                mPrewarmedViews.add(holder);
            }
        }
    }

    private void putViewsIntoPool() {
        for (var viewHolder : mPrewarmedViews) {
            putRecycledView(viewHolder);
        }
        mPrewarmedViews.clear();
    }

    @Override
    public @Nullable ViewHolder getRecycledView(int viewType) {
        stopCreatingViews();
        ViewHolder result = super.getRecycledView(viewType);
        if (result == null) {
            OmniboxMetrics.recordSuggestionsViewCreatedType(viewType);
        } else {
            OmniboxMetrics.recordSuggestionsViewReusedType(viewType);
        }
        return result;
    }
}
