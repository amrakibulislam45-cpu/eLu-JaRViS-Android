package com.elu.jarvis;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;
import android.util.Log;

/** Optional reboot auto-start, enabled by the user in Settings. */
public final class JarvisBootReceiver extends BroadcastReceiver {
    private static final String TAG = "eLuJaRViS";
    private static final String PREFS = "jarvis_prefs";
    private static final String KEY_AUTO_START = "auto_start_after_boot";

    @Override public void onReceive(Context context, Intent intent) {
        if (intent == null) return;
        String action = intent.getAction();
        if (!Intent.ACTION_BOOT_COMPLETED.equals(action)
                && !Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) return;

        boolean enabled = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)
                .getBoolean(KEY_AUTO_START, false);
        if (!enabled) return;

        try {
            Intent service = new Intent(context, JarvisBackendService.class);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                context.startForegroundService(service);
            } else {
                context.startService(service);
            }
        } catch (RuntimeException error) {
            // Android/OEM background-start policy can still deny an automatic restart.
            Log.w(TAG, "Automatic start after boot was blocked; open eLu JaRViS manually.", error);
        }
    }
}
