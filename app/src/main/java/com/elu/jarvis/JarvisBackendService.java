package com.elu.jarvis;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Intent;
import android.os.Build;
import android.os.Environment;
import android.os.IBinder;
import android.util.Log;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/** Keeps the embedded Python/Flask backend alive inside the app (fully standalone). */
public class JarvisBackendService extends Service {
    private static final String TAG = "eLuJaRViS";
    private static final String CHANNEL = "elu_jarvis_service";
    private static final int NOTIFICATION_ID = 7101;
    private final ExecutorService executor = Executors.newSingleThreadExecutor();
    private volatile boolean started = false;

    @Override public void onCreate() { super.onCreate(); createChannel(); }

    @Override public int onStartCommand(Intent intent, int flags, int startId) {
        Notification n = serviceNotification("লোকাল AI ইঞ্জিন চালু হচ্ছে…");
        startForeground(NOTIFICATION_ID, n);
        if (!started) {
            started = true;
            executor.execute(() -> startEmbeddedBackend());
        }
        return START_STICKY;
    }

    private void startEmbeddedBackend() {
        try {
            AndroidBridge.initialize(getApplicationContext());
            File home = new File(getFilesDir(), "eLuJaRViS");
            File data = new File(home, "data");
            File frontend = new File(home, "frontend");
            if (!home.exists()) home.mkdirs(); if (!data.exists()) data.mkdirs();
            File marker = new File(home, ".assets_version");
            String version = String.valueOf(getPackageManager().getPackageInfo(getPackageName(), 0).lastUpdateTime);
            String saved = marker.exists() ? new String(java.nio.file.Files.readAllBytes(marker.toPath()), "UTF-8").trim() : "";
            if (!frontend.exists() || !version.equals(saved)) {
                copyAssetTree("frontend", frontend);
                java.nio.file.Files.write(marker.toPath(), version.getBytes("UTF-8"));
            }
            File env = new File(home, ".env");
            if (!env.exists()) copyAssetFile("default.env", env);

            if (!PythonRuntime.isAvailable()) {
                Log.e(TAG, "Chaquopy Python runtime missing: build the APK with Gradle + Chaquopy plugin");
                updateNotification("Python runtime নেই — Gradle/GitHub Actions দিয়ে বিল্ড করুন");
                JarvisWidgetProvider.refresh(this, "Python runtime নেই");
                return;
            }
            PythonRuntime.start(this);
            String storageRoot = AndroidBridge.externalStorageRoot();
            PythonRuntime.call("jarvis_android", "start_server", home.getAbsolutePath(), data.getAbsolutePath(),
                    frontend.getAbsolutePath(), storageRoot);
            updateNotification("eLu JaRViS চালু — অ্যাপের ভেতরেই চলছে");
            JarvisWidgetProvider.refresh(this, "ইঞ্জিন অনলাইন · ফোনের ভেতরে চলছে");
            Log.i(TAG, "Embedded Python backend started at http://127.0.0.1:8765");
        } catch (Throwable e) {
            Log.e(TAG, "Embedded backend failed", e);
            updateNotification("Backend চালু হয়নি — অ্যাপ আবার খুলুন");
            JarvisWidgetProvider.refresh(this, "ইঞ্জিন চালু হয়নি");
        }
    }

    private void copyAssetTree(String assetPath, File target) throws Exception {
        String[] children = getAssets().list(assetPath);
        if (children == null || children.length == 0) {
            File parent = target.getParentFile(); if (parent != null) parent.mkdirs();
            try (InputStream in = getAssets().open(assetPath); FileOutputStream out = new FileOutputStream(target)) {
                byte[] buffer = new byte[8192]; int len; while ((len = in.read(buffer)) > 0) out.write(buffer, 0, len);
            }
            return;
        }
        if (!target.exists()) target.mkdirs();
        for (String child : children) copyAssetTree(assetPath + "/" + child, new File(target, child));
    }

    private void copyAssetFile(String asset, File target) throws Exception {
        try (InputStream in = getAssets().open(asset); FileOutputStream out = new FileOutputStream(target)) {
            byte[] buffer = new byte[8192]; int len; while ((len = in.read(buffer)) > 0) out.write(buffer, 0, len);
        }
    }

    private void createChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm.getNotificationChannel(CHANNEL) == null) nm.createNotificationChannel(
                    new NotificationChannel(CHANNEL, "eLu JaRViS background engine", NotificationManager.IMPORTANCE_LOW));
        }
    }

    private Notification serviceNotification(String text) {
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(this, CHANNEL) : new Notification.Builder(this);
        Intent open = new Intent(this, MainActivity.class);
        open.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        PendingIntent content = PendingIntent.getActivity(this, 7101, open,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        return b.setSmallIcon(android.R.drawable.stat_notify_sync).setContentTitle("eLu JaRViS").setContentText(text)
                .setContentIntent(content).setOngoing(true).setCategory(Notification.CATEGORY_SERVICE).build();
    }

    private void updateNotification(String text) {
        NotificationManager nm = (NotificationManager) getSystemService(NOTIFICATION_SERVICE);
        nm.notify(NOTIFICATION_ID, serviceNotification(text));
    }

    @Override public void onDestroy() {
        try {
            if (PythonRuntime.isStarted()) PythonRuntime.call("jarvis_android", "stop_server");
        } catch (Throwable e) { Log.w(TAG, "Python server shutdown: " + e.getMessage()); }
        executor.shutdownNow(); super.onDestroy();
    }

    @Override public IBinder onBind(Intent intent) { return null; }
}
