package com.elu.jarvis;

import android.provider.AlarmClock;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.ContentResolver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.location.Location;
import android.location.LocationManager;
import android.media.AudioManager;
import android.media.MediaMetadataRetriever;
import android.net.Uri;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.provider.CallLog;
import android.provider.ContactsContract;
import android.provider.Settings;
import android.telephony.SmsManager;
import android.speech.tts.TextToSpeech;
import android.speech.tts.UtteranceProgressListener;
import android.hardware.camera2.CameraManager;
import android.text.TextUtils;
import android.webkit.MimeTypeMap;
import org.json.JSONArray;
import org.json.JSONObject;
import java.io.File;
import java.util.Locale;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** Native Android device operations (battery, notifications, SMS, calls, sensors, settings...). */
public final class AndroidBridge {
    private static Context app;
    private static TextToSpeech tts;
    private static CountDownLatch ttsReady;
    private static final Map<String, CountDownLatch> TTS_PENDING = new ConcurrentHashMap<>();
    private static final Map<String, String> TTS_ERRORS = new ConcurrentHashMap<>();
    private static final AtomicInteger TTS_SEQUENCE = new AtomicInteger();
    private static PowerManager.WakeLock wakeLock;
    private static final Handler MAIN = new Handler(Looper.getMainLooper());
    private static final String CHANNEL = "elu_jarvis_alerts";
    private static final String CHANNEL_SILENT = "elu_jarvis_alerts_silent";

    private AndroidBridge() {}

    public static void initialize(Context context) {
        app = context.getApplicationContext();
        ApiKeyVault.initialize(app);
        ensureNotificationChannel();
    }

    private static Context ctx() {
        if (app == null) throw new IllegalStateException("Android bridge not initialized");
        return app;
    }

    private static void ensureNotificationChannel() {
        if (Build.VERSION.SDK_INT >= 26) {
            NotificationManager nm = (NotificationManager) ctx().getSystemService(Context.NOTIFICATION_SERVICE);
            if (nm.getNotificationChannel(CHANNEL) == null) {
                nm.createNotificationChannel(new NotificationChannel(CHANNEL, "eLu JaRViS alerts", NotificationManager.IMPORTANCE_DEFAULT));
            }
            if (nm.getNotificationChannel(CHANNEL_SILENT) == null) {
                nm.createNotificationChannel(new NotificationChannel(CHANNEL_SILENT, "eLu JaRViS silent alerts", NotificationManager.IMPORTANCE_LOW));
            }
        }
    }

    private static String json(JSONObject value) { return value.toString(); }

    public static String batteryJson() {
        Context c = ctx();
        Intent i = c.registerReceiver(null, new android.content.IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        JSONObject o = new JSONObject();
        try {
            if (i == null) return "{}";
            int level = i.getIntExtra(BatteryManager.EXTRA_LEVEL, -1);
            int scale = i.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
            int status = i.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
            int plugged = i.getIntExtra(BatteryManager.EXTRA_PLUGGED, 0);
            int temp = i.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, -1);
            o.put("percentage", (level >= 0 && scale > 0) ? Math.round(level * 100f / scale) : JSONObject.NULL);
            o.put("status", status == BatteryManager.BATTERY_STATUS_CHARGING ? "CHARGING" : status == BatteryManager.BATTERY_STATUS_FULL ? "FULL" : "DISCHARGING");
            o.put("plugged", plugged == 0 ? "UNPLUGGED" : plugged == BatteryManager.BATTERY_PLUGGED_USB ? "USB" : plugged == BatteryManager.BATTERY_PLUGGED_AC ? "AC" : "WIRELESS");
            o.put("temperature", temp >= 0 ? temp / 10.0 : JSONObject.NULL);
            o.put("health", i.getIntExtra(BatteryManager.EXTRA_HEALTH, -1));
        } catch (Exception ignored) {}
        return json(o);
    }

    @SuppressWarnings("deprecation")
    public static String wifiJson() {
        JSONObject o = new JSONObject();
        try {
            WifiManager wm = (WifiManager) ctx().getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            WifiInfo wi = wm == null ? null : wm.getConnectionInfo();
            if (wi != null) {
                o.put("ssid", wi.getSSID()); o.put("bssid", wi.getBSSID());
                o.put("ip", intToIp(wi.getIpAddress())); o.put("link_speed_mbps", wi.getLinkSpeed());
                o.put("network_id", wi.getNetworkId());
            }
        } catch (Exception e) { try { o.put("error", e.getMessage()); } catch (Exception ignored) {} }
        return json(o);
    }

    private static String intToIp(int value) {
        return (value & 0xff) + "." + ((value >> 8) & 0xff) + "." + ((value >> 16) & 0xff) + "." + ((value >> 24) & 0xff);
    }

    public static String locationJson() {
        JSONObject o = new JSONObject();
        try {
            LocationManager lm = (LocationManager) ctx().getSystemService(Context.LOCATION_SERVICE);
            Location best = null;
            for (String provider : lm.getProviders(true)) {
                try {
                    Location candidate = lm.getLastKnownLocation(provider);
                    if (candidate != null && (best == null || candidate.getTime() > best.getTime())) best = candidate;
                } catch (SecurityException ignored) {}
            }
            if (best == null) return "{}";
            o.put("latitude", best.getLatitude()); o.put("longitude", best.getLongitude());
            o.put("accuracy", best.getAccuracy()); o.put("provider", best.getProvider()); o.put("time", best.getTime());
        } catch (Exception e) { try { o.put("error", e.getMessage()); } catch (Exception ignored) {} }
        return json(o);
    }

    public static String deviceJson() {
        JSONObject o = new JSONObject();
        try {
            o.put("model", Build.MODEL); o.put("brand", Build.BRAND); o.put("manufacturer", Build.MANUFACTURER);
            o.put("device", Build.DEVICE); o.put("android", Build.VERSION.RELEASE); o.put("sdk", Build.VERSION.SDK_INT);
            o.put("product", Build.PRODUCT); o.put("app_package", ctx().getPackageName());
        } catch (Exception ignored) {}
        return json(o);
    }

    public static String notifyUser(String title, String body, String id, boolean sound) {
        ensureNotificationChannel();
        Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(ctx(), sound ? CHANNEL : CHANNEL_SILENT) : new Notification.Builder(ctx());
        b.setSmallIcon(android.R.drawable.stat_notify_sync).setContentTitle(title).setContentText(body)
                .setStyle(new Notification.BigTextStyle().bigText(body)).setAutoCancel(true);
        if (sound && Build.VERSION.SDK_INT < 26) b.setDefaults(Notification.DEFAULT_SOUND);
        int n = id == null ? 1 : Math.abs(id.hashCode());
        ((NotificationManager) ctx().getSystemService(Context.NOTIFICATION_SERVICE)).notify(n, b.build());
        return "notification posted";
    }

    public static String toast(String message) {
        MAIN.post(() -> android.widget.Toast.makeText(ctx(), message, android.widget.Toast.LENGTH_SHORT).show());
        return "toast posted";
    }

    public static String speak(String text, String language, double rate) {
        return speak(text, language, rate, 1.0);
    }

    public static String speak(String text, String language, double rate, double pitch) {
        final CountDownLatch ready;
        synchronized (AndroidBridge.class) {
            if (tts == null && ttsReady == null) {
                ttsReady = new CountDownLatch(1);
                MAIN.post(() -> {
                    synchronized (AndroidBridge.class) {
                        tts = new TextToSpeech(ctx(), status -> {
                            synchronized (AndroidBridge.class) {
                                if (tts != null && status == TextToSpeech.SUCCESS) installTtsListener(tts);
                                if (ttsReady != null) ttsReady.countDown();
                            }
                        });
                    }
                });
            }
            ready = ttsReady;
        }
        try {
            if (ready != null && !ready.await(8, TimeUnit.SECONDS))
                throw new IllegalStateException("Android Text-to-Speech initialization timed out");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Speech request interrupted", e);
        }

        String utteranceId = "elu-jarvis-tts-" + TTS_SEQUENCE.incrementAndGet();
        CountDownLatch completed = new CountDownLatch(1);
        synchronized (AndroidBridge.class) {
            if (tts == null) throw new IllegalStateException("Android Text-to-Speech engine unavailable");
            if (!TextUtils.isEmpty(language)) {
                int languageResult = tts.setLanguage(Locale.forLanguageTag(language.replace('_', '-')));
                if (languageResult == TextToSpeech.LANG_MISSING_DATA || languageResult == TextToSpeech.LANG_NOT_SUPPORTED)
                    throw new IllegalStateException("এই ভাষার জন্য Android TTS voice data ইনস্টল করা নেই");
            }
            tts.setSpeechRate((float) Math.max(0.5, Math.min(2.0, rate)));
            tts.setPitch((float) Math.max(0.5, Math.min(2.0, pitch)));
            TTS_PENDING.put(utteranceId, completed);
            int result = tts.speak(text == null ? "" : text.substring(0, Math.min(3000, text.length())),
                    TextToSpeech.QUEUE_FLUSH, null, utteranceId);
            if (result == TextToSpeech.ERROR) {
                TTS_PENDING.remove(utteranceId);
                throw new IllegalStateException("Android Text-to-Speech rejected the request");
            }
        }
        try {
            if (!completed.await(180, TimeUnit.SECONDS))
                throw new IllegalStateException("Android Text-to-Speech playback timed out");
        } catch (InterruptedException e) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("Speech playback interrupted", e);
        } finally {
            TTS_PENDING.remove(utteranceId);
        }
        String speechError = TTS_ERRORS.remove(utteranceId);
        if (speechError != null) throw new IllegalStateException("Android TTS playback failed: " + speechError);
        return "finished";
    }

    private static void installTtsListener(TextToSpeech engine) {
        engine.setOnUtteranceProgressListener(new UtteranceProgressListener() {
            private void complete(String id) {
                CountDownLatch latch = TTS_PENDING.remove(id);
                if (latch != null) latch.countDown();
            }
            @Override public void onStart(String id) {}
            @Override public void onDone(String id) { complete(id); }
            @Override public void onError(String id) { TTS_ERRORS.put(id, "TTS engine returned an error"); complete(id); }
            @Override public void onError(String id, int errorCode) { TTS_ERRORS.put(id, "TTS error code " + errorCode); complete(id); }
            @Override public void onStop(String id, boolean interrupted) { complete(id); }
        });
    }

    public static String stopSpeaking() {
        synchronized (AndroidBridge.class) {
            if (tts != null) tts.stop();
            for (CountDownLatch latch : TTS_PENDING.values()) latch.countDown();
            TTS_PENDING.clear();
            TTS_ERRORS.clear();
        }
        return "stopped";
    }

    public static boolean hasNativeTtsService() {
        try {
            Intent intent = new Intent(TextToSpeech.Engine.INTENT_ACTION_TTS_SERVICE);
            return !ctx().getPackageManager().queryIntentServices(intent, 0).isEmpty();
        } catch (Exception e) { return false; }
    }

    public static String vibrate(long milliseconds) {
        Vibrator v = (Vibrator) ctx().getSystemService(Context.VIBRATOR_SERVICE);
        if (v != null && v.hasVibrator()) {
            if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(Math.max(1, Math.min(10000, milliseconds)), VibrationEffect.DEFAULT_AMPLITUDE));
            else v.vibrate(Math.max(1, Math.min(10000, milliseconds)));
        }
        return "vibrating";
    }

    public static String torch(boolean on) {
        try {
            CameraManager cm = (CameraManager) ctx().getSystemService(Context.CAMERA_SERVICE);
            String[] ids = cm.getCameraIdList();
            for (String id : ids) {
                android.hardware.camera2.CameraCharacteristics ch = cm.getCameraCharacteristics(id);
                Boolean flash = ch.get(android.hardware.camera2.CameraCharacteristics.FLASH_INFO_AVAILABLE);
                Integer facing = ch.get(android.hardware.camera2.CameraCharacteristics.LENS_FACING);
                if (Boolean.TRUE.equals(flash) && (facing == null || facing == android.hardware.camera2.CameraCharacteristics.LENS_FACING_BACK)) {
                    cm.setTorchMode(id, on); return on ? "torch on" : "torch off";
                }
            }
            throw new IllegalStateException("এই ডিভাইসে Flash LED নেই");
        } catch (Exception e) { throw new IllegalStateException("ফ্ল্যাশলাইট নিয়ন্ত্রণ ব্যর্থ: " + e.getMessage()); }
    }

    private static int streamType(String s) {
        if (s == null) return AudioManager.STREAM_MUSIC;
        switch (s.toLowerCase(Locale.ROOT)) {
            case "ring": case "ringer": return AudioManager.STREAM_RING;
            case "alarm": return AudioManager.STREAM_ALARM;
            case "notification": return AudioManager.STREAM_NOTIFICATION;
            case "system": return AudioManager.STREAM_SYSTEM;
            case "voice_call": case "call": return AudioManager.STREAM_VOICE_CALL;
            default: return AudioManager.STREAM_MUSIC;
        }
    }

    public static String volumeJson() {
        AudioManager am = (AudioManager) ctx().getSystemService(Context.AUDIO_SERVICE);
        JSONObject o = new JSONObject();
        try {
            String[] names = {"music", "ring", "alarm", "notification", "system", "voice_call"};
            for (String n : names) { int s = streamType(n); JSONObject v = new JSONObject(); v.put("current", am.getStreamVolume(s)); v.put("max", am.getStreamMaxVolume(s)); o.put(n, v); }
        } catch (Exception ignored) {}
        return json(o);
    }

    public static String setVolume(String stream, int level) {
        AudioManager am = (AudioManager) ctx().getSystemService(Context.AUDIO_SERVICE);
        int type = streamType(stream); int max = am.getStreamMaxVolume(type);
        am.setStreamVolume(type, Math.max(0, Math.min(max, level)), 0);
        return "volume updated";
    }

    public static String setBrightness(int level) {
        if (!Settings.System.canWrite(ctx())) {
            Intent i = new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, Uri.parse("package:" + ctx().getPackageName()));
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); ctx().startActivity(i);
            throw new SecurityException("স্ক্রিন ব্রাইটনেস পরিবর্তনের জন্য 'Modify system settings' অনুমতি দিন");
        }
        Settings.System.putInt(ctx().getContentResolver(), Settings.System.SCREEN_BRIGHTNESS, Math.max(0, Math.min(255, level)));
        return "brightness updated";
    }

    public static String clipboardGet() {
        ClipboardManager cm = (ClipboardManager) ctx().getSystemService(Context.CLIPBOARD_SERVICE);
        return cm.hasPrimaryClip() && cm.getPrimaryClip().getItemCount() > 0 ? String.valueOf(cm.getPrimaryClip().getItemAt(0).coerceToText(ctx())) : "";
    }

    public static String clipboardSet(String value) {
        ClipboardManager cm = (ClipboardManager) ctx().getSystemService(Context.CLIPBOARD_SERVICE);
        cm.setPrimaryClip(ClipData.newPlainText("eLu JaRViS", value == null ? "" : value)); return "clipboard updated";
    }

    public static String cameraInfoJson() {
        JSONArray a = new JSONArray();
        try {
            CameraManager cm = (CameraManager) ctx().getSystemService(Context.CAMERA_SERVICE);
            for (String id : cm.getCameraIdList()) {
                android.hardware.camera2.CameraCharacteristics c = cm.getCameraCharacteristics(id);
                JSONObject x = new JSONObject(); x.put("id", id); x.put("facing", c.get(android.hardware.camera2.CameraCharacteristics.LENS_FACING));
                x.put("flash", c.get(android.hardware.camera2.CameraCharacteristics.FLASH_INFO_AVAILABLE)); a.put(x);
            }
        } catch (Exception ignored) {}
        return a.toString();
    }

    public static String smsListJson(int limit, String box) {
        JSONArray a = new JSONArray();
        Uri uri = Uri.parse("content://sms/" + (("sent".equalsIgnoreCase(box)) ? "sent" : "inbox"));
        try (Cursor c = ctx().getContentResolver().query(uri, new String[]{"address", "body", "date", "type"}, null, null, "date DESC")) {
            if (c != null) while (c.moveToNext() && a.length() < Math.max(1, Math.min(100, limit))) {
                JSONObject x = new JSONObject(); x.put("number", c.getString(0)); x.put("body", c.getString(1)); x.put("received", c.getLong(2)); x.put("type", c.getInt(3)); a.put(x);
            }
        } catch (Exception e) { throw new SecurityException("SMS পড়তে READ_SMS অনুমতি দিন: " + e.getMessage()); }
        return a.toString();
    }

    public static String sendSms(String number, String message) {
        SmsManager.getDefault().sendTextMessage(number, null, message, null, null);
        return "SMS sent";
    }

    public static String contactsJson() {
        JSONArray a = new JSONArray();
        try (Cursor c = ctx().getContentResolver().query(ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                new String[]{ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME, ContactsContract.CommonDataKinds.Phone.NUMBER}, null, null,
                ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME + " ASC")) {
            if (c != null) while (c.moveToNext() && a.length() < 2000) {
                JSONObject x = new JSONObject(); x.put("name", c.getString(0)); x.put("number", c.getString(1)); a.put(x);
            }
        } catch (Exception e) { throw new SecurityException("Contacts পড়তে READ_CONTACTS অনুমতি দিন: " + e.getMessage()); }
        return a.toString();
    }

    public static String callLogJson(int limit) {
        JSONArray a = new JSONArray();
        try (Cursor c = ctx().getContentResolver().query(CallLog.Calls.CONTENT_URI,
                new String[]{CallLog.Calls.NUMBER, CallLog.Calls.DATE, CallLog.Calls.TYPE, CallLog.Calls.DURATION}, null, null,
                CallLog.Calls.DATE + " DESC")) {
            if (c != null) while (c.moveToNext() && a.length() < Math.max(1, Math.min(100, limit))) {
                JSONObject x = new JSONObject(); x.put("number", c.getString(0)); x.put("date", c.getLong(1));
                x.put("type", c.getInt(2)); x.put("duration", c.getLong(3)); a.put(x);
            }
        } catch (Exception e) { throw new SecurityException("Call log পড়তে READ_CALL_LOG অনুমতি দিন: " + e.getMessage()); }
        return a.toString();
    }

    public static String phoneCall(String number) {
        if (ctx().checkSelfPermission(android.Manifest.permission.CALL_PHONE) != PackageManager.PERMISSION_GRANTED)
            throw new SecurityException("ফোন কলের জন্য CALL_PHONE অনুমতি দিন");
        Intent i = new Intent(Intent.ACTION_CALL, Uri.parse("tel:" + Uri.encode(number)));
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); ctx().startActivity(i); return "calling";
    }

    public static String listPackagesJson(boolean includeSystem) {
        JSONArray a = new JSONArray();
        PackageManager pm = ctx().getPackageManager();
        for (PackageInfo p : pm.getInstalledPackages(0)) {
            boolean sys = (p.applicationInfo.flags & android.content.pm.ApplicationInfo.FLAG_SYSTEM) != 0;
            if (includeSystem || !sys) a.put(p.packageName);
        }
        return a.toString();
    }

    public static String launchApp(String packageName) {
        Intent i = ctx().getPackageManager().getLaunchIntentForPackage(packageName);
        if (i == null) throw new IllegalArgumentException("অ্যাপটি ইনস্টল নেই বা launch activity পাওয়া যায়নি: " + packageName);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); ctx().startActivity(i); return packageName + " চালু করা হয়েছে";
    }

    public static String openUrl(String url) {
        Intent i = new Intent(Intent.ACTION_VIEW, Uri.parse(url)); i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); ctx().startActivity(i); return "লিংক খোলা হয়েছে";
    }

    private static Uri fileUri(File file) {
        return JarvisFileProvider.uriFor(ctx(), file);
    }

    public static String openFile(String path) {
        File f = new File(path);
        if (!f.exists()) throw new IllegalArgumentException("ফাইল পাওয়া যায়নি: " + path);
        String ext = android.webkit.MimeTypeMap.getFileExtensionFromUrl(f.getName());
        String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext == null ? "" : ext.toLowerCase(Locale.ROOT));
        Intent i = new Intent(Intent.ACTION_VIEW); i.setDataAndType(fileUri(f), mime == null ? "*/*" : mime);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION); ctx().startActivity(i); return "ফাইল খোলা হয়েছে";
    }

    public static String shareFile(String path) {
        File f = new File(path); if (!f.exists()) throw new IllegalArgumentException("ফাইল পাওয়া যায়নি");
        Intent i = new Intent(Intent.ACTION_SEND); i.setType("*/*"); i.putExtra(Intent.EXTRA_STREAM, fileUri(f));
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_GRANT_READ_URI_PERMISSION);
        ctx().startActivity(Intent.createChooser(i, "eLu JaRViS দিয়ে শেয়ার করুন").addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); return "share opened";
    }

    public static String setAlarm(int hour, int minute, String label) {
        Intent i = new Intent(AlarmClock.ACTION_SET_ALARM);
        i.putExtra(AlarmClock.EXTRA_HOUR, hour); i.putExtra(AlarmClock.EXTRA_MINUTES, minute);
        i.putExtra(AlarmClock.EXTRA_MESSAGE, label); i.putExtra(AlarmClock.EXTRA_SKIP_UI, true);
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); ctx().startActivity(i); return String.format(Locale.ROOT, "%02d:%02d এ অ্যালার্ম সেট করার অনুরোধ পাঠানো হয়েছে", hour, minute);
    }

    public static String openSettings(String panel) {
        String action;
        switch (panel == null ? "settings" : panel.toLowerCase(Locale.ROOT)) {
            case "wifi": action = Settings.ACTION_WIFI_SETTINGS; break;
            case "bluetooth": action = Settings.ACTION_BLUETOOTH_SETTINGS; break;
            case "display": action = Settings.ACTION_DISPLAY_SETTINGS; break;
            case "sound": action = Settings.ACTION_SOUND_SETTINGS; break;
            case "battery": action = Settings.ACTION_BATTERY_SAVER_SETTINGS; break;
            case "apps": action = Settings.ACTION_APPLICATION_SETTINGS; break;
            case "location": action = Settings.ACTION_LOCATION_SOURCE_SETTINGS; break;
            case "security": action = Settings.ACTION_SECURITY_SETTINGS; break;
            case "privacy": action = Settings.ACTION_PRIVACY_SETTINGS; break;
            case "brightness": action = Settings.ACTION_MANAGE_WRITE_SETTINGS; break;
            default: action = Settings.ACTION_SETTINGS;
        }
        Intent i = new Intent(action); if ("brightness".equals(panel)) i.setData(Uri.parse("package:" + ctx().getPackageName()));
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK); ctx().startActivity(i); return panel + " সেটিংস খোলা হয়েছে";
    }

    public static String wakeLock(boolean on) {
        PowerManager pm = (PowerManager) ctx().getSystemService(Context.POWER_SERVICE);
        synchronized (AndroidBridge.class) {
            if (on) {
                if (wakeLock == null || !wakeLock.isHeld()) { wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "eLuJaRViS:Assistant"); wakeLock.acquire(10 * 60 * 1000L); }
            } else if (wakeLock != null && wakeLock.isHeld()) { wakeLock.release(); wakeLock = null; }
        }
        return on ? "wake lock acquired (10 min max)" : "wake lock released";
    }

    public static long videoDurationMs(String path) {
        MediaMetadataRetriever r = new MediaMetadataRetriever();
        try { r.setDataSource(path); String d = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION); return d == null ? 0 : Long.parseLong(d); }
        finally { try { r.release(); } catch (Exception ignored) {} }
    }

    public static String extractVideoFrames(String path, int count, String outputDir) {
        JSONArray a = new JSONArray(); MediaMetadataRetriever r = new MediaMetadataRetriever();
        try {
            r.setDataSource(path); String value = r.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION);
            long duration = value == null ? 0 : Long.parseLong(value);
            if (duration <= 0) return "[]";
            File dir = new File(outputDir); if (!dir.exists()) dir.mkdirs();
            int n = Math.max(1, Math.min(12, count));
            for (int i = 0; i < n; i++) {
                long ms = (long) (duration * (i + 0.5) / n);
                android.graphics.Bitmap frame = r.getFrameAtTime(ms * 1000, MediaMetadataRetriever.OPTION_CLOSEST_SYNC);
                if (frame == null) continue;
                File out = new File(dir, String.format(Locale.ROOT, "frame_%02d.jpg", i));
                try (java.io.FileOutputStream stream = new java.io.FileOutputStream(out)) { frame.compress(android.graphics.Bitmap.CompressFormat.JPEG, 86, stream); }
                frame.recycle(); JSONObject x = new JSONObject(); x.put("time", ms / 1000.0); x.put("path", out.getAbsolutePath()); a.put(x);
            }
        } catch (Exception e) { throw new IllegalStateException("ভিডিও ফ্রেম বের করা যায়নি: " + e.getMessage()); }
        finally { try { r.release(); } catch (Exception ignored) {} }
        return a.toString();
    }

    public static String externalStorageRoot() { return Environment.getExternalStorageDirectory().getAbsolutePath(); }
}
