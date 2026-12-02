# eLu JARVIS — Repository Audit ও উন্নয়ন নোট

## Repository snapshot

অডিট করা উৎস: `eLu-JaRViS-Android/` ZIP, ১০৬টি entry, প্রায় ৭৮৭ KB uncompressed source/assets।

- Android: Java `MainActivity`, `AndroidBridge`, `JarvisBackendService`, widget, file provider, WebView permission bridge.
- Embedded backend: Chaquopy Python 3.13 + Flask, SQLite-backed settings and user data.
- Frontend: HTML/CSS/JavaScript single-page UI, voice dashboard, provider settings, PWA assets.
- AI: Gemini, Groq, OpenRouter, OpenAI-compatible endpoint এবং optional Ollama; multiple-key handling, model discovery/healing ও provider fallback বিদ্যমান ছিল।
- Tests: API/auth, API key handling, first-run setup, LLM model healing, service utilities.

## Runtime architecture

1. `JarvisBackendService` local app files/assets প্রস্তুত করে, Chaquopy চালায় এবং `jarvis_android.start_server()` থেকে `127.0.0.1:8765`-এ Flask server চালু করে।
2. `MainActivity` local Flask health endpoint প্রস্তুত হওয়া পর্যন্ত অপেক্ষা করে এবং trusted local origin-এ WebView লোড করে।
3. Frontend `API` helper দিয়ে authenticated `/api/*` endpoints ব্যবহার করে। AI request `routes/api.py` → `services/agent.py`/`services/llm.py` → নির্বাচিত provider-এ যায়।
4. Speech input browser SpeechRecognition, Android SpeechRecognizer অথবা explicit consent-সহ recorded cloud transcription হতে পারে। Speech output Android TextToSpeech অথবা browser SpeechSynthesis ব্যবহার করে।
5. User settings SQLite settings table-এ থাকে; provider runtime configuration `.env` থেকে load হয়। নতুন Android build-এ recognized secret variables Keystore vault থেকে process memory-তে load হয়; non-secret settings `.env`-এ থাকে।

## এই আপডেটে করা হয়েছে

- `services/voice.py`: voice state machine, valid transition validation, mode/settings validation, capability-based STT/TTS routing এবং adaptive speech rate policy.
- `/api/voice/*`: preferences GET/POST, status/state, route, native TTS start/stop endpoints; voice settings SQLite-এ persist হয় এবং frontend state lifecycle serial queue দিয়ে backend state machine-এ sync হয়।
- Cloud audio upload: default বন্ধ; user-এর `allow_cloud_audio` consent এবং non-`LOCAL_ONLY` mode ছাড়া `/api/voice/stt` upload গ্রহণ করে না। Processed temporary audio file শেষে মুছে ফেলা হয়।
- Frontend: state lifecycle, engine capability display, voice personalities, adaptive/manual speed, mode selector এবং explicit cloud-audio consent.
- Android on-device STT detection: Android 12+ `isOnDeviceRecognitionAvailable()` পরীক্ষা করে, এবং offline preference থাকলে `createOnDeviceSpeechRecognizer()` ব্যবহার করে। API availability না থাকলে offline দাবি করা হয় না।
- Android TTS completion/cancel: native TTS request actual utterance completion পর্যন্ত অপেক্ষা করে; stop endpoint active playback বন্ধ করে।
- `ApiKeyVault.java`: Android Keystore-এ generated AES key + AES-GCM; encrypted values private SharedPreferences-এ থাকে, per-alias AAD যুক্ত।
- `secret_store.py`: Android vault adapter, startup bootstrap এবং legacy `.env` secret migration-এ write-then-verify-then-remove flow. Android runtime-এ vault unavailable হলে backend fail-closed করে; plaintext `.env` fallback কেবল non-Android development environment-এর জন্য।
- WebView cleartext configuration: cleartext default নিষিদ্ধ; local Flask host (`127.0.0.1`, `localhost`) allowlist করা হয়েছে।
- App version: `2.1.0-hybrid` / versionCode 4.

## জানা সীমাবদ্ধতা / অসম্পূর্ণ acceptance criteria

- Dedicated low-power wake-word model নেই। বর্তমান foreground wake phrase আচরণ speech-recognition session পুনরাবৃত্তির ওপর নির্ভরশীল; এটি ২৪/৭ offline hotword detector নয় এবং app screen/permission/system policy-র সীমার মধ্যে চলে।
- Dedicated cloud neural TTS adapter নেই; `PREMIUM_CLOUD` TTS route ইচ্ছাকৃতভাবে unavailable ফেরায়।
- Whisper cloud transcription বিদ্যমান provider implementation-এর ওপর নির্ভর করে; local Whisper package/model যোগ করা হয়নি কারণ Android RAM/storage/CPU/Chaquopy fit যাচাই করা হয়নি।
- Android Keystore Java code ও Chaquopy Python adapter যোগ হয়েছে, কিন্তু এই environment-এ real Android device migration/Keystore round-trip চালানো সম্ভব হয়নি।
- API key vault Android app-এর secret variables-এ ব্যবহৃত হয়। Desktop development mode-এ `.env` fallback ইচ্ছাকৃতভাবে plaintext থাকে এবং private রাখা আবশ্যক।
- বর্তমান Android toolchain (AGP 8.6.1, Gradle plugin, Chaquopy 17.2.0, compileSdk 34, minSdk 24, targetSdk 30, Python 3.13) অডিট করা হয়েছে; targetSdk/Gradle/AGP একসঙ্গে upgrade করা হয়নি, কারণ foreground service, notification, storage ও WebView behaviour-এ runtime regression ঝুঁকি রয়েছে। Android 14+ target policy modernization-এর পৃথক device test এখনও দরকার।
- API integrations require user-supplied keys; no private credentials included.

## Verification record

এই repository rebuild session-এ automated checks চালানো হয়েছে। Actual device build/APK execution সম্পন্ন হয়েছে বলে দাবি করা হচ্ছে না। Final test/build results ZIP সরবরাহের আগে README-এর build command দিয়ে পুনরায় চালাতে হবে।
