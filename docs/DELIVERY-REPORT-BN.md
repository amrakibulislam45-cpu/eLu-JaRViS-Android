# eLu JaRViS 2.1.0 Hybrid — Delivery Report (বাংলা)

## 1. Repository audit

মূল ZIP-এ আগে থেকেই standalone Android app, Java WebView shell, Chaquopy/Python backend, frontend, SQLite settings, multiple AI providers ও multi-key provider handling ছিল। বিদ্যমান modules অযথা rewrite করা হয়নি। Source tree-তে ১০৬টি archive entry ছিল (প্রায় ৭৮৭ KB uncompressed)।

## 2. এই সংস্করণে বাস্তবায়িত পরিবর্তন

- Guarded voice state machine এবং mode/capability-aware STT/TTS router যোগ হয়েছে।
- Voice preferences `/api/voice/settings` দিয়ে SQLite-এ persist হয়; `/api/voice/route`, `/api/voice/state`, `/api/voice/status` এবং `/api/voice/stop` endpoint যোগ হয়েছে। Frontend state update serial queue দিয়ে backend-এ পাঠায়।
- `LOCAL_ONLY` mode-এ যাচাইকৃত Android on-device SpeechRecognizer না থাকলে STT unavailable দেখায়; cloud/browser locality অনুমান করে offline বলে না।
- Cloud audio upload default-এ বন্ধ; explicit cloud-audio consent আবশ্যক। `LOCAL_ONLY`, `LOW_POWER`, `DATA_SAVER` mode-এ server upload route-ও বন্ধ।
- Android native STT bridge on-device service availability পরীক্ষা করে; offline নির্বাচন হলে Android on-device recognizer ব্যবহার করে।
- Android Native TTS actual utterance completion পর্যন্ত অপেক্ষা করে, stop/cancel গ্রহণ করে এবং configured rate/pitch প্রয়োগ করে। Language TTS data unsupported হলে error দেয়।
- ১০টি voice profile, auto/slow/normal/fast/custom speed, rate/pitch control এবং foreground-only wake phrase availability indicator যোগ হয়েছে। Wake phrase-কে ২৪/৭ offline detector হিসেবে উপস্থাপন করা হয় না।
- `ApiKeyVault.java` Android Keystore-এ generated AES-256 key ব্যবহার করে AES-GCM encryption করে; encrypted records app-private SharedPreferences-এ থাকে এবং secret alias AAD দিয়ে বাঁধা।
- Startup legacy `.env` secrets write → verify → remove ধারায় vault-এ migrate হয়। Android runtime-এ vault unavailable হলে backend plaintext fallback-এ না গিয়ে fail-closed করে। Desktop development `.env` fallback অপরিবর্তিত।
- Network security config cleartext default বন্ধ রাখে এবং শুধু local Flask origin allow করে; TTS service discovery-এর package query ঘোষণা যোগ করা হয়েছে।

## 3. নতুন files

- `app/src/main/java/com/elu/jarvis/ApiKeyVault.java` — Android Keystore AES-GCM secret vault.
- `app/src/main/python/backend/services/voice.py` — voice state machine, settings validation, engine routing, adaptive rate.
- `app/src/main/python/backend/services/secret_store.py` — Keystore adapter, secret migration/bootstrap, desktop fallback.
- `app/src/main/res/xml/network_security_config.xml` — local-only cleartext policy.
- `tests/test_voice.py` — voice state and routing policy tests.
- `tests/test_secret_store.py` — secret alias, fail-closed and migration tests.
- `docs/ARCHITECTURE-AUDIT-BN.md` — repository audit and architecture notes.
- `docs/DELIVERY-REPORT-BN.md` — this report.

## 4. পরিবর্তিত প্রধান files

`app/build.gradle`, `app/src/main/AndroidManifest.xml`, `app/src/main/java/com/elu/jarvis/AndroidBridge.java`, `MainActivity.java`, `JarvisWebInterface.java`, `app/src/main/python/jarvis_android.py`, `backend/app.py`, `backend/config.py`, `backend/routes/api.py`, `backend/services/android_native.py`, frontend `js/app.js`, `js/voice.js`, `js/views-core.js`, `app/src/main/assets/default.env`, `README-BN.md`, `docs/FEATURE-MATRIX-BN.md`.

## 5. Verification results

**Passed:** Python compile/AST checks; all frontend JavaScript syntax checks; Android XML parsing; 46 unit tests across voice, secret storage, core services and LLM model-healing suites (0 failures).

**Not run:** API/auth/key/first-run suites (`tests.test_api`, `tests.test_api_keys`, `tests.test_first_run_setup`) because Flask is unavailable in the execution runtime. Flask 3.1.2 is pinned in `requirements-android.txt`; installing dependencies was blocked by the runtime's unavailable package network.

**Android build:** not run. This execution environment has no Gradle executable, Android SDK path or Gradle wrapper. Therefore no APK was generated and Java/Android compilation is not claimed as passed.

## 6. Build workflow security

- GitHub Actions workflow-এ hardcoded release keystore password সরানো হয়েছে। Protected GitHub Secrets (`KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, optional `KEY_PASSWORD`) থাকলেই release signing চালু হয়।
- Signing secrets না থাকলে workflow standard Android debug key দিয়ে `assembleDebug` তৈরি করে; এটি production release key বা existing install-এর update signing key-এর বিকল্প নয়।
- Temporary keystore runner-এর temporary directory-তে রাখা হয় এবং build শেষে মুছে ফেলা হয়। Repository-তে private signing credentials রাখা হয় না।

## 7. Remaining acceptance work

- Build with the included GitHub Actions workflow or Android Studio toolchain (JDK 17, Gradle 8.7, Android SDK 34, Python 3.13).
- Run Android Keystore migration/read/write and encrypted key persistence on real Android device/emulator.
- Verify installed Bengali and English Android TTS voices and Android on-device speech recognition by device/API version.
- Validate Android 14+ foreground-service/notification/storage policies before raising `targetSdk` beyond 30.
- A dedicated low-power wake-word model and premium cloud neural TTS adapter are not included; their routes report unavailable rather than pretending they work.
- Local Whisper model is not bundled; cloud transcription requires explicit consent and configured supported provider.

## 8. Build coordinates

- Package: `com.elu.jarvis`
- Version: `2.1.0-hybrid` (`versionCode 4`)
- minSdk 24, targetSdk 30, compileSdk 34
- Chaquopy 17.2.0 / CPython 3.13
- Release APK path after a successful external Gradle build: `app/build/outputs/apk/release/` (no APK exists in this delivery ZIP).
