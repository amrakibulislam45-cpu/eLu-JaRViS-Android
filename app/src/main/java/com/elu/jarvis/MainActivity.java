package com.elu.jarvis;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.Environment;
import android.provider.Settings;
import android.view.View;
import android.view.Window;
import android.webkit.CookieManager;
import android.webkit.GeolocationPermissions;
import android.webkit.PermissionRequest;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.speech.SpeechRecognizer;
import android.speech.RecognizerIntent;
import android.speech.RecognitionListener;
import java.util.Locale;
import org.json.JSONObject;
import android.widget.FrameLayout;
import android.widget.ProgressBar;
import android.widget.Toast;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.ArrayList;

public class MainActivity extends Activity {
    private static final String SERVER_URL = "http://127.0.0.1:8765/";
    private static final int REQ_WEB_PERMISSIONS = 4101;
    private static final int REQ_LOCATION_PERMISSION = 4102;
    private static final int REQ_FILE_CHOOSER = 4103;
    private static final int REQ_NATIVE_SPEECH_PERMISSION = 4104;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private WebView webView;
    private ProgressBar progressBar;
    private ValueCallback<Uri[]> filePathCallback;
    private PermissionRequest pendingWebPermission;
    private GeolocationPermissions.Callback pendingGeoCallback;
    private String pendingGeoOrigin;
    private boolean pageLoaded = false;
    private JarvisWebInterface jarvisWebInterface;
    private SpeechRecognizer speechRecognizer;
    private String pendingSpeechLanguage = "bn-BD";
    private boolean pendingPreferOffline = false;

    @Override protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Window window = getWindow();
        // Dark HUD system bars; the app content sits between them (no AndroidX needed).
        window.setStatusBarColor(Color.rgb(4, 9, 20));
        window.setNavigationBarColor(Color.rgb(4, 9, 20));
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.rgb(4, 9, 20));
        webView = new WebView(this);
        webView.setBackgroundColor(Color.rgb(4, 9, 20));
        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setSupportZoom(false);
        settings.setBuiltInZoomControls(false);
        settings.setDisplayZoomControls(false);
        settings.setLoadWithOverviewMode(true);
        settings.setUseWideViewPort(true);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(true);
        settings.setJavaScriptCanOpenWindowsAutomatically(false);
        settings.setSupportMultipleWindows(false);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) settings.setSafeBrowsingEnabled(true);
        CookieManager cookies = CookieManager.getInstance();
        cookies.setAcceptCookie(true);
        cookies.setAcceptThirdPartyCookies(webView, false);
        jarvisWebInterface = new JarvisWebInterface(this);
        webView.addJavascriptInterface(jarvisWebInterface, "JarvisAndroid");

        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(100);
        progressBar.setProgressTintList(android.content.res.ColorStateList.valueOf(Color.rgb(71, 220, 255)));
        FrameLayout.LayoutParams progressParams = new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, dp(3));
        root.addView(webView, new FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));
        root.addView(progressBar, progressParams);
        setContentView(root);

        webView.setWebViewClient(new WebViewClient() {
            @Override public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) { return handleNavigation(request.getUrl()); }
            @Override public boolean shouldOverrideUrlLoading(WebView view, String url) { return handleNavigation(Uri.parse(url)); }
            @Override public void onPageStarted(WebView view, String url, android.graphics.Bitmap favicon) {
                progressBar.setVisibility(View.VISIBLE); super.onPageStarted(view, url, favicon);
            }
            @Override public void onPageFinished(WebView view, String url) { progressBar.setVisibility(View.GONE); pageLoaded = true; super.onPageFinished(view, url); }
            @Override public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
                super.onReceivedError(view, request, error);
                if (request.isForMainFrame() && !pageLoaded) showStartupError("লোকাল AI ইঞ্জিনে সংযোগ করা যাচ্ছে না।");
            }
        });
        webView.setWebChromeClient(new WebChromeClient() {
            @Override public void onProgressChanged(WebView view, int p) { progressBar.setProgress(p); progressBar.setVisibility(p >= 100 ? View.GONE : View.VISIBLE); }
            @Override public void onPermissionRequest(PermissionRequest request) { runOnUiThread(() -> handleWebPermissionRequest(request)); }
            @Override public void onGeolocationPermissionsShowPrompt(String origin, GeolocationPermissions.Callback callback) { handleGeolocationPrompt(origin, callback); }
            @Override public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (filePathCallback != null) filePathCallback.onReceiveValue(null);
                filePathCallback = callback;
                Intent intent;
                try { intent = params.createIntent(); }
                catch (Exception e) { intent = new Intent(Intent.ACTION_OPEN_DOCUMENT); intent.addCategory(Intent.CATEGORY_OPENABLE); intent.setType("*/*"); }
                try { startActivityForResult(intent, REQ_FILE_CHOOSER); return true; }
                catch (ActivityNotFoundException e) { filePathCallback = null; Toast.makeText(MainActivity.this, "ফাইল বাছাই করার অ্যাপ পাওয়া যায়নি", Toast.LENGTH_LONG).show(); return false; }
            }
        });

        startBackendService();
        // Always wait for the embedded engine before restoring the web UI.
        // A saved WebView URL may point to localhost before the foreground service is ready.
        if (!PythonRuntime.isAvailable()) {
            // Built without the Chaquopy plugin (e.g. CodeAssist's own builder): the engine can never
            // start, so say so right away instead of showing a loader for over a minute.
            showStartupError("এই APK-তে Python ইঞ্জিন নেই। Gradle (Chaquopy plugin) বা GitHub Actions দিয়ে বিল্ড করা APK ইনস্টল করুন।");
        } else {
            showStartupPage();
            waitForBackend(0);
        }
        showPermissionOnboarding();
    }

    private void startBackendService() {
        Intent service = new Intent(this, JarvisBackendService.class);
        if (Build.VERSION.SDK_INT >= 26) startForegroundService(service); else startService(service);
    }

    public void startNativeSpeechRecognition(String language) {
        startNativeSpeechRecognition(language, false);
    }

    public void startNativeSpeechRecognition(String language, boolean preferOffline) {
        runOnUiThread(() -> {
            pendingSpeechLanguage = (language == null || language.trim().isEmpty()) ? "bn-BD" : language;
            pendingPreferOffline = preferOffline;
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                requestPermissions(new String[]{Manifest.permission.RECORD_AUDIO}, REQ_NATIVE_SPEECH_PERMISSION);
                return;
            }
            runNativeSpeechRecognition();
        });
    }

    public void cancelNativeSpeechRecognition() {
        dispatchSpeechEvent("cancelled", "", true);
        stopNativeSpeechRecognition();
    }

    private void runNativeSpeechRecognition() {
        runOnUiThread(() -> {
            try {
                if (!SpeechRecognizer.isRecognitionAvailable(this)) {
                    dispatchSpeechEvent("error", "এই ডিভাইসে Android Speech Recognition service নেই", true);
                    return;
                }
                stopNativeSpeechRecognition();
                if (pendingPreferOffline && Build.VERSION.SDK_INT >= Build.VERSION_CODES.S
                        && SpeechRecognizer.isOnDeviceRecognitionAvailable(this)) {
                    speechRecognizer = SpeechRecognizer.createOnDeviceSpeechRecognizer(this);
                } else {
                    speechRecognizer = SpeechRecognizer.createSpeechRecognizer(this);
                }
                speechRecognizer.setRecognitionListener(new RecognitionListener() {
                    @Override public void onReadyForSpeech(Bundle params) { dispatchSpeechEvent("ready", "", false); }
                    @Override public void onBeginningOfSpeech() { dispatchSpeechEvent("begin", "", false); }
                    @Override public void onRmsChanged(float rmsdB) {}
                    @Override public void onBufferReceived(byte[] buffer) {}
                    @Override public void onEndOfSpeech() {}
                    @Override public void onError(int error) {
                        String message;
                        switch (error) {
                            case SpeechRecognizer.ERROR_NETWORK: case SpeechRecognizer.ERROR_NETWORK_TIMEOUT: message = "Speech recognition-এর জন্য network সংযোগ দরকার"; break;
                            case SpeechRecognizer.ERROR_NO_MATCH: case SpeechRecognizer.ERROR_SPEECH_TIMEOUT: message = "কোনো কথা শনাক্ত করা যায়নি"; break;
                            case SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS: message = "Microphone permission দেওয়া হয়নি"; break;
                            default: message = "Speech recognition error: " + error;
                        }
                        dispatchSpeechEvent("error", message, true);
                        stopNativeSpeechRecognition();
                    }
                    @Override public void onResults(Bundle results) {
                        java.util.ArrayList<String> matches = results.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                        dispatchSpeechEvent("result", matches == null || matches.isEmpty() ? "" : matches.get(0), true);
                        stopNativeSpeechRecognition();
                    }
                    @Override public void onPartialResults(Bundle partialResults) {
                        java.util.ArrayList<String> matches = partialResults.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
                        dispatchSpeechEvent("partial", matches == null || matches.isEmpty() ? "" : matches.get(0), false);
                    }
                    @Override public void onEvent(int eventType, Bundle params) {}
                });
                Intent intent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, pendingSpeechLanguage);
                intent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_PREFERENCE, pendingSpeechLanguage);
                intent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
                intent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 3);
                speechRecognizer.startListening(intent);
            } catch (Exception e) {
                dispatchSpeechEvent("error", "Speech recognition চালু হয়নি: " + e.getMessage(), true);
                stopNativeSpeechRecognition();
            }
        });
    }

    public void stopNativeSpeechRecognition() {
        runOnUiThread(() -> {
            if (speechRecognizer != null) {
                try { speechRecognizer.cancel(); } catch (Exception ignored) {}
                try { speechRecognizer.destroy(); } catch (Exception ignored) {}
                speechRecognizer = null;
            }
        });
    }

    private void dispatchSpeechEvent(String type, String value, boolean done) {
        if (webView == null) return;
        try {
            JSONObject detail = new JSONObject();
            detail.put("type", type); detail.put("text", value == null ? "" : value); detail.put("final", done);
            String script = "window.dispatchEvent(new CustomEvent('jarvis-native-speech',{detail:" + detail.toString() + "}));";
            runOnUiThread(() -> { if (webView != null) webView.evaluateJavascript(script, null); });
        } catch (Exception ignored) {}
    }

    private void showStartupPage() {
        String html = "<!doctype html><html lang='bn'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
                + "<style>body{margin:0;background:#040914;color:#eaf7ff;font:16px Arial;display:grid;min-height:100vh;place-items:center}.box{max-width:430px;margin:24px;padding:28px;border:1px solid #18334d;border-radius:24px;background:#0b1728;text-align:center}h1{letter-spacing:3px;color:#62d9ff}p{color:#b9c9dc;line-height:1.7}.orb{width:64px;height:64px;margin:16px auto;border-radius:50%;border:2px solid #42dfff;box-shadow:0 0 32px #11b9ff;animation:spin 3s linear infinite}@keyframes spin{to{transform:rotate(360deg)}}button{border:0;border-radius:22px;padding:12px 22px;background:#62d9ff;color:#04101c;font-weight:bold}</style>"
                + "<div class='box'><div class='orb'></div><h1>eLu JaRViS</h1><p>আপনার ফোনের ভেতরেই AI ইঞ্জিন প্রস্তুত হচ্ছে…<br>প্রথমবার চালু হতে একটু সময় লাগতে পারে।</p><p style='font-size:12px'>Standalone Android Engine</p></div></html>";
        webView.loadDataWithBaseURL(SERVER_URL, html, "text/html", "UTF-8", null);
    }

    private void waitForBackend(int attempt) {
        new Thread(() -> {
            boolean ready = false;
            HttpURLConnection connection = null;
            try {
                connection = (HttpURLConnection) new URL("http://127.0.0.1:8765/api/health").openConnection();
                connection.setConnectTimeout(400); connection.setReadTimeout(700);
                ready = connection.getResponseCode() == 200;
            } catch (Exception ignored) {
            } finally { if (connection != null) connection.disconnect(); }
            final boolean success = ready;
            runOnUiThread(() -> {
                if (success) { pageLoaded = false; webView.loadUrl(SERVER_URL); }
                else if (attempt < 300) handler.postDelayed(() -> waitForBackend(attempt + 1), 250);
                else showStartupError("Embedded Python/Flask ইঞ্জিন চালু হয়নি। অ্যাপ বন্ধ করে আবার খুলুন।");
            });
        }, "jarvis-health-check").start();
    }

    private void showStartupError(String message) {
        if (webView == null) return;
        String safe = message.replace("'", "&#39;");
        String html = "<!doctype html><html lang='bn'><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'><style>body{margin:0;background:#040914;color:#eee;font:16px Arial;display:grid;min-height:100vh;place-items:center}.box{max-width:440px;margin:24px;padding:26px;background:#101d2e;border:1px solid #29415d;border-radius:22px;text-align:center}p{line-height:1.7;color:#c3d0df}button{margin:8px;padding:12px 20px;border:0;border-radius:20px;background:#62d9ff;font-weight:bold}</style><div class='box'><h2>eLu JaRViS</h2><p>" + safe + "</p><button onclick='location.reload()'>আবার চেষ্টা করুন</button><p style='font-size:12px'>এই অ্যাপের backend APK-এর মধ্যেই চলে; অন্য কোনো অ্যাপ লাগে না।</p></div></html>";
        webView.loadDataWithBaseURL(SERVER_URL, html, "text/html", "UTF-8", null);
    }

    private boolean handleNavigation(Uri uri) {
        if (uri == null) return true;
        String scheme = uri.getScheme() == null ? "" : uri.getScheme();
        if (isTrustedServerOrigin(uri)) return false;
        if ("http".equalsIgnoreCase(scheme) || "https".equalsIgnoreCase(scheme)
                || "mailto".equalsIgnoreCase(scheme) || "tel".equalsIgnoreCase(scheme)) {
            try { startActivity(new Intent(Intent.ACTION_VIEW, uri)); }
            catch (ActivityNotFoundException ignored) { Toast.makeText(this, "এই লিংক খোলার অ্যাপ পাওয়া যায়নি", Toast.LENGTH_SHORT).show(); }
            return true;
        }
        return true;
    }

    private boolean isTrustedServerOrigin(Uri uri) {
        if (uri == null || !"http".equalsIgnoreCase(uri.getScheme())) return false;
        String host = uri.getHost(); int port = uri.getPort();
        return ("127.0.0.1".equals(host) || "localhost".equalsIgnoreCase(host)) && (port == -1 || port == 8765);
    }

    private void handleWebPermissionRequest(PermissionRequest request) {
        if (!isTrustedServerOrigin(request.getOrigin())) { request.deny(); return; }
        ArrayList<String> needed = new ArrayList<>();
        for (String resource : request.getResources()) {
            if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource) && checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) needed.add(Manifest.permission.RECORD_AUDIO);
            if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(resource) && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) needed.add(Manifest.permission.CAMERA);
        }
        if (needed.isEmpty()) request.grant(allowedWebResources(request.getResources()));
        else { pendingWebPermission = request; requestPermissions(needed.toArray(new String[0]), REQ_WEB_PERMISSIONS); }
    }

    private String[] allowedWebResources(String[] requested) {
        ArrayList<String> allowed = new ArrayList<>();
        for (String resource : requested) {
            if (PermissionRequest.RESOURCE_AUDIO_CAPTURE.equals(resource) && checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) allowed.add(resource);
            if (PermissionRequest.RESOURCE_VIDEO_CAPTURE.equals(resource) && checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED) allowed.add(resource);
        }
        return allowed.toArray(new String[0]);
    }

    private void handleGeolocationPrompt(String origin, GeolocationPermissions.Callback callback) {
        if (!isTrustedServerOrigin(Uri.parse(origin))) { callback.invoke(origin, false, false); return; }
        boolean granted = checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
                || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
        if (granted) callback.invoke(origin, true, false);
        else { pendingGeoOrigin = origin; pendingGeoCallback = callback; requestPermissions(new String[]{Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION}, REQ_LOCATION_PERMISSION); }
    }

    public static void requestAllFeaturePermissions(Activity activity) {
        ArrayList<String> permissions = new ArrayList<>();
        String[] base = {Manifest.permission.CAMERA, Manifest.permission.RECORD_AUDIO,
                Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION,
                Manifest.permission.READ_CONTACTS, Manifest.permission.READ_SMS, Manifest.permission.SEND_SMS,
                Manifest.permission.READ_CALL_LOG, Manifest.permission.CALL_PHONE, Manifest.permission.READ_PHONE_STATE};
        for (String p : base) permissions.add(p);
        if (Build.VERSION.SDK_INT >= 33) {
            permissions.add("android.permission.POST_NOTIFICATIONS");
            permissions.add("android.permission.READ_MEDIA_IMAGES");
            permissions.add("android.permission.READ_MEDIA_VIDEO");
            permissions.add("android.permission.READ_MEDIA_AUDIO");
            if (Build.VERSION.SDK_INT >= 34) permissions.add("android.permission.READ_MEDIA_VISUAL_USER_SELECTED");
        } else {
            permissions.add(Manifest.permission.READ_EXTERNAL_STORAGE);
            if (Build.VERSION.SDK_INT <= 28) permissions.add(Manifest.permission.WRITE_EXTERNAL_STORAGE);
        }
        ArrayList<String> missing = new ArrayList<>();
        for (String p : permissions) {
            try { if (activity.checkSelfPermission(p) != PackageManager.PERMISSION_GRANTED) missing.add(p); }
            catch (Exception ignored) {}
        }
        if (!missing.isEmpty()) activity.requestPermissions(missing.toArray(new String[0]), 4201);
        else Toast.makeText(activity, "সব নির্বাচিত runtime permission দেওয়া আছে", Toast.LENGTH_SHORT).show();
    }

    private void showPermissionOnboarding() {
        boolean shown = getPreferences(MODE_PRIVATE).getBoolean("permission_intro", false);
        if (shown) return;
        getPreferences(MODE_PRIVATE).edit().putBoolean("permission_intro", true).apply();
        handler.postDelayed(() -> {
            if (isFinishing()) return;
            new AlertDialog.Builder(this).setTitle("eLu JaRViS permissions")
                    .setMessage("Camera, microphone, location, contacts, SMS, call log, calls ও notification-এর মতো ঐচ্ছিক Android সুবিধা চালাতে সংশ্লিষ্ট অনুমতি লাগবে। আপনি চাইলে সব একসাথে অনুমতি দিতে পারেন; না দিলে ওই সুবিধাগুলো সীমিত থাকবে।")
                    .setPositiveButton("Runtime অনুমতি", (d, w) -> requestAllFeaturePermissions(this))
                    .setNeutralButton("Storage / System Access", (d, w) -> openSpecialAccessOptions())
                    .setNegativeButton("পরে", null).show();
        }, 1800);
    }

    private void openSpecialAccessOptions() {
        String[] items = {"All files access (File Manager)", "Modify system settings (Brightness)", "Battery optimization exemption", "App battery settings"};
        new AlertDialog.Builder(this).setTitle("eLu JaRViS special access")
                .setItems(items, (dialog, which) -> {
                    try {
                        Intent intent;
                        if (which == 0 && Build.VERSION.SDK_INT >= 30) {
                            intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, Uri.parse("package:" + getPackageName()));
                        } else if (which == 1 && Build.VERSION.SDK_INT >= 23) {
                            intent = new Intent(Settings.ACTION_MANAGE_WRITE_SETTINGS, Uri.parse("package:" + getPackageName()));
                        } else if (which == 2 && Build.VERSION.SDK_INT >= 23) {
                            intent = new Intent("android.settings.REQUEST_IGNORE_BATTERY_OPTIMIZATIONS", Uri.parse("package:" + getPackageName()));
                        } else {
                            intent = new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName()));
                        }
                        startActivity(intent);
                    } catch (Exception e) {
                        startActivity(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.parse("package:" + getPackageName())));
                    }
                }).setNegativeButton("বন্ধ", null).show();
    }

    @Override public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_WEB_PERMISSIONS && pendingWebPermission != null) {
            String[] granted = allowedWebResources(pendingWebPermission.getResources());
            if (granted.length > 0) pendingWebPermission.grant(granted); else pendingWebPermission.deny();
            pendingWebPermission = null;
        } else if (requestCode == REQ_LOCATION_PERMISSION && pendingGeoCallback != null) {
            boolean granted = checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
                    || checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED;
            pendingGeoCallback.invoke(pendingGeoOrigin, granted, false); pendingGeoCallback = null; pendingGeoOrigin = null;
        } else if (requestCode == REQ_NATIVE_SPEECH_PERMISSION) {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) runNativeSpeechRecognition();
            else dispatchSpeechEvent("error", "Microphone permission দেওয়া হয়নি", true);
        }
    }

    @Override protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode == REQ_FILE_CHOOSER && filePathCallback != null) {
            Uri[] results = null;
            if (resultCode == RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int count = data.getClipData().getItemCount(); results = new Uri[count];
                    for (int i = 0; i < count; i++) results[i] = data.getClipData().getItemAt(i).getUri();
                } else if (data.getData() != null) results = new Uri[]{data.getData()};
            }
            filePathCallback.onReceiveValue(results); filePathCallback = null;
        }
    }

    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    @Override protected void onSaveInstanceState(Bundle out) { if (webView != null) webView.saveState(out); super.onSaveInstanceState(out); }
    @Override public void onBackPressed() { if (webView != null && webView.canGoBack()) webView.goBack(); else super.onBackPressed(); }
    @Override protected void onDestroy() {
        if (filePathCallback != null) filePathCallback.onReceiveValue(null);
        if (pendingWebPermission != null) pendingWebPermission.deny();
        stopNativeSpeechRecognition();
        if (webView != null) { webView.stopLoading(); webView.loadUrl("about:blank"); webView.destroy(); webView = null; }
        super.onDestroy();
    }
}
