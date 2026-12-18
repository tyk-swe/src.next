// Exercise the WebAPK service DEX embedded in XoBrowser without installing a website.
package com.xobrowser.test;

import android.app.Activity;
import android.app.Instrumentation;
import android.app.Notification;
import android.app.NotificationManager;
import android.content.Context;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.service.notification.StatusBarNotification;
import android.util.Log;

public final class WebApkProbe extends Instrumentation {
    private static final String TAG = "xobrowser-test";
    private static final int ID = 145;

    @Override
    public void onCreate(Bundle args) {
        super.onCreate(args);
        start();
    }

    private static void checkActive(NotificationManager manager, boolean expected) {
        for (int i = 0; i < 50; ++i) {
            boolean active = false;
            for (StatusBarNotification n : manager.getActiveNotifications()) {
                if (TAG.equals(n.getTag()) && n.getId() == ID) active = true;
            }
            if (active == expected) return;
            SystemClock.sleep(100);
        }
        throw new AssertionError("Expected active notification = " + expected);
    }

    private void exercise() throws Exception {
        Context context = getTargetContext();
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        Class<?> type = Class.forName("org.chromium.webapk.lib.runtime_library.WebApkServiceImpl");
        Bundle args = new Bundle();
        args.putInt("host_browser_uid", context.getApplicationInfo().uid);
        Object service = type.getConstructor(Context.class, Bundle.class).newInstance(context, args);
        Notification notification = new Notification.Builder(context)
                .setContentTitle("Local WebAPK test")
                .setSmallIcon(android.R.drawable.ic_dialog_info)
                .setPriority(Notification.PRIORITY_LOW)
                .build();
        checkActive(manager, false);
        try {
            type.getMethod("notifyNotificationWithChannel", String.class, int.class,
                    Notification.class, String.class)
                    .invoke(service, TAG, ID, notification, "Test");
            checkActive(manager, true);
            type.getMethod("cancelNotification", String.class, int.class).invoke(service, TAG, ID);
            checkActive(manager, false);
        } finally {
            manager.cancel(TAG, ID);
        }
    }

    @Override
    public void onStart() {
        Bundle result = new Bundle();
        try {
            exercise();
            result.putString("test", "PASS API " + Build.VERSION.SDK_INT + " post and cancel");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable t) {
            result.putString("test", Log.getStackTraceString(t));
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
