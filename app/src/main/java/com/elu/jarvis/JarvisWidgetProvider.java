package com.elu.jarvis;

import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.widget.RemoteViews;

/** Home-screen Open/Stop controls for eLu JaRViS. */
public final class JarvisWidgetProvider extends AppWidgetProvider {
    static final String ACTION_STOP = "com.elu.jarvis.action.WIDGET_STOP";

    @Override public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        for (int id : ids) {
            RemoteViews views = new RemoteViews(context.getPackageName(), R.layout.jarvis_widget);

            Intent open = new Intent(context, MainActivity.class);
            open.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP);
            PendingIntent openPending = PendingIntent.getActivity(context, id, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            views.setOnClickPendingIntent(R.id.widget_open, openPending);

            Intent stop = new Intent(context, JarvisWidgetActionReceiver.class);
            stop.setAction(ACTION_STOP);
            stop.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
            PendingIntent stopPending = PendingIntent.getBroadcast(context, id, stop,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            views.setOnClickPendingIntent(R.id.widget_stop, stopPending);
            manager.updateAppWidget(id, views);
        }
    }

    static void refresh(Context context, String status) {
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        ComponentName widget = new ComponentName(context, JarvisWidgetProvider.class);
        int[] ids = manager.getAppWidgetIds(widget);
        for (int id : ids) {
            RemoteViews views = new RemoteViews(context.getPackageName(), R.layout.jarvis_widget);
            views.setTextViewText(R.id.widget_status, status);
            Intent open = new Intent(context, MainActivity.class);
            PendingIntent openPending = PendingIntent.getActivity(context, id, open,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            views.setOnClickPendingIntent(R.id.widget_open, openPending);
            Intent stop = new Intent(context, JarvisWidgetActionReceiver.class);
            stop.setAction(ACTION_STOP);
            stop.putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID, id);
            PendingIntent stopPending = PendingIntent.getBroadcast(context, id, stop,
                    PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
            views.setOnClickPendingIntent(R.id.widget_stop, stopPending);
            manager.updateAppWidget(id, views);
        }
    }
}
