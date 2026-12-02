package com.elu.jarvis;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;
import android.os.Build;
import android.speech.SpeechRecognizer;
import org.json.JSONObject;
import android.webkit.JavascriptInterface;

/** Explicit opt-in entry points for Android's special/runtime permissions. */
public final class JarvisWebInterface {
    private final Activity activity;
    JarvisWebInterface(Activity activity) { this.activity = activity; }


    @JavascriptInterface public void startSpeechRecognition(String language) {
        if (activity instanceof MainActivity) ((MainActivity) activity).startNativeSpeechRecognition(language, false);
    }
    @JavascriptInterface public void startSpeechRecognitionWithOptions(String language, boolean preferOffline) {
        if (activity instanceof MainActivity) ((MainActivity) activity).startNativeSpeechRecognition(language, preferOffline);
    }
    @JavascriptInterface public String getSpeechCapabilities() {
        JSONObject result = new JSONObject();
        try {
            boolean recognition = SpeechRecognizer.isRecognitionAvailable(activity);
            boolean onDevice = Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
                    && SpeechRecognizer.isOnDeviceRecognitionAvailable(activity);
            result.put("android_recognition_available", recognition);
            result.put("android_on_device_available", onDevice);
            result.put("native_tts_available", AndroidBridge.hasNativeTtsService());
            result.put("android_sdk", Build.VERSION.SDK_INT);
        } catch (Exception ignored) {}
        return result.toString();
    }
    @JavascriptInterface public void cancelSpeechRecognition() {
        if (activity instanceof MainActivity) ((MainActivity) activity).cancelNativeSpeechRecognition();
    }

    @JavascriptInterface public void requestFeaturePermissions() {
        activity.runOnUiThread(() -> MainActivity.requestAllFeaturePermissions(activity));
    }
    @JavascriptInterface public void requestStorageAccess() {
        activity.runOnUiThread(() -> {
            if (Build.VERSION.SDK_INT >= 30 && !Environment.isExternalStorageManager()) {
                Intent i = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                        Uri.parse("package:" + activity.getPackageName()));
                activity.startActivity(i);
            }
        });
    }
    @JavascriptInterface public void requestWriteSettings() {
        activity.runOnUiThread(() -> {
            if (Build.VERSION.SDK_INT >= 23 && !Settings.System.canWrite(activity)) {
                Intent i = new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS,
                        Uri.parse("package:" + activity.getPackageName()));
                activity.startActivity(i);
            }
        });
    }
    @JavascriptInterface public void requestBatteryOptimizationExemption() {
        activity.runOnUiThread(() -> {
            if (Build.VERSION.SDK_INT >= 23) {
                android.os.PowerManager pm = (android.os.PowerManager) activity.getSystemService(Activity.POWER_SERVICE);
                if (pm != null && !pm.isIgnoringBatteryOptimizations(activity.getPackageName())) {
                    try {
                        Intent i = new Intent("android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS",
                                Uri.parse("package:" + activity.getPackageName()));
                        activity.startActivity(i);
                    } catch (Exception e) {
                        activity.startActivity(new Intent("android.settings.IGNORE_BATTERY_OPTIMIZATION_SETTINGS"));
                    }
                }
            }
        });
    }


    @JavascriptInterface public boolean isAutoStartAfterBootEnabled() {
        return activity.getSharedPreferences("jarvis_prefs", Activity.MODE_PRIVATE)
                .getBoolean("auto_start_after_boot", false);
    }
    @JavascriptInterface public void setAutoStartAfterBoot(boolean enabled) {
        activity.getSharedPreferences("jarvis_prefs", Activity.MODE_PRIVATE)
                .edit().putBoolean("auto_start_after_boot", enabled).apply();
    }

    @JavascriptInterface public void openAppSettings() {
        activity.runOnUiThread(() -> activity.startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                Uri.parse("package:" + activity.getPackageName()))));
    }
}
