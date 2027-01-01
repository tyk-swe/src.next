// Copyright 2015 The Chromium Authors
// Use of this source code is governed by a BSD-style license that can be
// found in the LICENSE file.

package org.chromium.chrome.browser.firstrun;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertTrue;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;

import android.os.Bundle;

import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.annotation.Config;

import org.chromium.base.supplier.OneshotSupplierImpl;
import org.chromium.base.test.BaseRobolectricTestRule;
import org.chromium.base.test.BaseRobolectricTestRunner;
import org.chromium.components.signin.AccountManagerFacade;
import org.chromium.components.signin.AccountManagerFacadeProvider;

/** Tests the standalone first-run sequence on Nougat. */
@RunWith(BaseRobolectricTestRunner.class)
@Config(manifest = Config.NONE, sdk = {24, 25})
public class FirstRunFlowSequencerTest {
    private static class TestSequencer extends FirstRunFlowSequencer {
        int callbacks;
        boolean supervised;
        boolean showSearchEnginePage;
        final Bundle properties = new Bundle();

        TestSequencer(OneshotSupplierImpl<Boolean> childStatus) {
            super(new OneshotSupplierImpl<>(), childStatus);
        }

        @Override
        protected boolean shouldShowSearchEnginePage() {
            return showSearchEnginePage;
        }

        @Override
        public void onFlowIsKnown(boolean isChild) {
            callbacks++;
            supervised = isChild;
            updateFirstRunProperties(properties);
        }
    }

    @Test
    public void waitsForSupervisionWithoutEnumeratingAccountsAgain() {
        AccountManagerFacade accounts = mock(AccountManagerFacade.class);
        AccountManagerFacadeProvider.setInstanceForTests(accounts);
        OneshotSupplierImpl<Boolean> childStatus = new OneshotSupplierImpl<>();
        TestSequencer sequencer = new TestSequencer(childStatus);
        sequencer.start();
        sequencer.start();
        BaseRobolectricTestRule.runAllBackgroundAndUi();
        assertEquals(0, sequencer.callbacks);

        childStatus.set(true);
        BaseRobolectricTestRule.runAllBackgroundAndUi();
        assertEquals(1, sequencer.callbacks);
        assertTrue(sequencer.supervised);
        assertFalse(sequencer.properties.getBoolean(FirstRunActivityBase.SHOW_HISTORY_SYNC_PAGE));
        assertFalse(sequencer.properties.getBoolean(FirstRunActivityBase.SHOW_SEARCH_ENGINE_PAGE));
        verifyNoInteractions(accounts);
    }

    @Test
    public void preservesSearchEngineChoiceWithoutASyncPrompt() {
        OneshotSupplierImpl<Boolean> childStatus = new OneshotSupplierImpl<>();
        childStatus.set(false);
        TestSequencer sequencer = new TestSequencer(childStatus);
        sequencer.showSearchEnginePage = true;
        assertEquals(0, sequencer.callbacks);
        sequencer.start();
        assertEquals(1, sequencer.callbacks);
        assertFalse(sequencer.supervised);
        assertTrue(sequencer.properties.getBoolean(FirstRunActivityBase.SHOW_SEARCH_ENGINE_PAGE));
        assertFalse(sequencer.properties.getBoolean(FirstRunActivityBase.SHOW_HISTORY_SYNC_PAGE));
        assertEquals(2, sequencer.properties.size());

        sequencer.showSearchEnginePage = false;
        sequencer.updateFirstRunProperties(sequencer.properties);
        assertFalse(sequencer.properties.getBoolean(FirstRunActivityBase.SHOW_SEARCH_ENGINE_PAGE));
        assertFalse(sequencer.properties.getBoolean(FirstRunActivityBase.SHOW_HISTORY_SYNC_PAGE));
    }
}
