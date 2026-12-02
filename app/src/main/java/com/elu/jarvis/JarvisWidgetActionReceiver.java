package com.elu.jarvis;

import android.appwidget.AppWidgetManager;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Handles the home-screen Stop button. Opening the app starts the engine again. */
public final class JarvisWidgetActionReceiver extends BroadcastReceiver {
    @Override public void onReceive(Context context, Intent intent) {
        if (intent == null || !JarvisWidgetProvider.ACTION_STOP.equals(intent.getAction())) return;
        context.stopService(new Intent(context, JarvisBackendService.class));
        JarvisWidgetProvider.refresh(context, "ইঞ্জিন বন্ধ করা হয়েছে");
    }
}
