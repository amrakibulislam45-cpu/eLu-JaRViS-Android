# eLu JaRViS — Standalone Android / CodeAssist Edit + Cloud Build

**লক্ষ্য:** কোনো আলাদা অ্যাপ বা টার্মিনাল ছাড়াই eLu JaRViS সম্পূর্ণ স্বতন্ত্র (standalone) অ্যাপ হিসেবে চালানো। Native Android foreground service-এর মাধ্যমে Python backend APK-এর মধ্যে embed করা হয়েছে। অ্যাপের backend প্রথমবার চালু হলে app-private storage-এ নিজে data/database/frontend প্রস্তুত করে।

## ১. প্রকল্পে কী কী রয়েছে

- `app/src/main/java/` — Native Android activity, WebView shell, foreground backend service, permission bridge এবং device API implementation।
- `app/src/main/python/backend/` — মূল Python/Flask backend: AI/LLM, chat/agent, memory, auth, tasks/reminders, files, documents, image/video analysis, coding assistant/project tools, education, finance, communication, security, smart-home, automation এবং API routes।
- `app/src/main/python/jarvis_android.py` — Chaquopy-এর embedded Python runtime থেকে লোকাল Flask server চালু করে।
- `app/src/main/assets/frontend/` — মূল web UI, styles, icons, views ও assets।
- `app/src/main/assets/default.env` — প্রথমবারের configuration template; কোনো ব্যক্তিগত API key রাখা নেই।
- `JarvisWidgetProvider` — হোম-স্ক্রিন Open/Stop widget; `JarvisBootReceiver` — ঐচ্ছিক reboot auto-start।

মূল frontend/backend feature module-গুলো রাখা হয়েছে। ডিভাইসের কাজ (ব্যাটারি, নোটিফিকেশন, SMS, কল, সেন্সর, সেটিংস ইত্যাদি) সরাসরি Android-এর native Java API দিয়ে হয়; কোনো বাইরের অ্যাপ বা executable চালানো হয় না।

## ২. CodeAssist-এ edit এবং ফোন থেকেই APK build

**গুরুত্বপূর্ণ বাস্তব সীমাবদ্ধতা:** CodeAssist-এ এই project import করে ফাইল দেখা যাবে; Java/XML edit করা যাবে, আর Python/JavaScript ফাইল text হিসেবে edit করা যেতে পারে। কিন্তু CodeAssist-এর বর্তমান build engine custom Gradle plugin চালায় না। এই project-এর Python backend embed করতে `com.chaquo.python` plugin অপরিহার্য; তাই CodeAssist-এর ভিতরে সরাসরি এই project-এর APK build হবে না। CodeAssist-এর নিজস্ব project/build limitations: https://github.com/tyron12233/CodeAssist#limitations

কম্পিউটার ছাড়াই ফোন থেকে build করার জন্য এই ZIP-এ `.github/workflows/build-android.yml` রাখা হয়েছে। এটি GitHub Actions-এ Android APK build করবে:

1. ZIP extract করে CodeAssist-এ `settings.gradle` থাকা project root খুলুন; source edit করতে পারবেন।
2. পুরো project একটি GitHub repository-তে upload/push করুন। CodeAssist-এর GitHub integration বা GitHub Android app ব্যবহার করা যায়।
3. GitHub repository → **Actions** → **Build eLu JaRViS Android APK** → **Run workflow** চাপুন। `main`/`master` branch-এ push করলেও build স্বয়ংক্রিয়ভাবে শুরু হবে।
4. Workflow সফল হলে Actions run খুলে **Artifacts → eLu-JaRViS-release-APK** download করুন। ZIP extract করে APK install করুন।

GitHub Actions build runner-এ JDK 17, Gradle 8.7, Android SDK 34 ও Python 3.13 স্বয়ংক্রিয়ভাবে setup করা আছে। কোনো API key বা `.env` secret GitHub-এ দেওয়ার প্রয়োজন নেই; APK install করার পর অ্যাপের Settings-এ নিজের AI provider key বসাবেন।

### বিকল্প: Android Studio / সাধারণ Gradle build environment

এই project `Android Gradle Plugin 8.6.1 + Chaquopy 17.2.0 + Python 3.13 + Gradle 8.7`-এর জন্য কনফিগার করা। Android SDK platform 34, build-tools 34.0.0 এবং build machine-এ Python 3.13 প্রয়োজন। Chaquopy-এর Python major/minor version build machine-এ app-এর সঙ্গে মিলতে হয়; Chaquopy 17.2.0 Android Gradle Plugin 7.3.x–9.5.x ও minSdk 24+ সমর্থন করে। বিস্তারিত: https://chaquo.com/chaquopy/doc/current/android.html

এই প্রস্তুতকরণ পরিবেশে Android SDK/Gradle/CodeAssist toolchain না থাকায় APK compile বা real-device runtime test করা যায়নি। ZIP-টি সম্পূর্ণ Android source project ও cloud-build workflow; ইতোমধ্যে তৈরি বা device-verified APK নয়।

## ৩. অ্যাপের প্রথম চালু

1. APK ইনস্টল করে eLu JaRViS খুলুন।
2. প্রথমবার Android-এর permission prompt আসবে। সব permission একসাথে দেওয়া বাধ্যতামূলক নয়; যে feature ব্যবহার করবেন শুধু সেই permission-ও দিতে পারেন।
3. Owner username/password বা PIN setup সম্পন্ন করুন।
4. Settings → AI Provider থেকে নিজের provider/API key দিন। Android APK-তে API key Android Keystore-সুরক্ষিত AES-GCM vault-এ থাকবে; desktop development mode-এ private `.env` fallback ব্যবহৃত হয়। ZIP-এর মধ্যে কোনো ব্যক্তিগত key নেই।
5. AI, web search, weather, cloud Whisper, email, image generation, smart-home server-এর মতো online/integrated feature-এর জন্য internet এবং সংশ্লিষ্ট API/service configuration প্রয়োজন। Ollama provider configuration রাখা হয়েছে, কিন্তু Ollama engine বা model APK-এর মধ্যে bundle করা হয়নি; সেটি আলাদাভাবে reachable local/remote server-এ চালু থাকতে হবে। Standalone মানে অন্য কোনো অ্যাপ ছাড়া চলে; সব AI কাজ offline হবে—এমন নয়।

## ৪. Android permission ও সেটিংস

Manifest-এ feature-সংশ্লিষ্ট permission declaration রাখা হয়েছে, কারণ এটি sideload/internal ব্যবহারের জন্য তৈরি। Android runtime ও special access prompt ব্যবহারকারীকেই অনুমোদন করতে হবে। সব permission জোর করে স্বয়ংক্রিয়ভাবে নেওয়া হয় না।

- Camera / Microphone — camera, live voice ও audio input।
- Location — অবস্থান ও location-aware tool।
- Contacts / SMS / Call log / Phone — সংশ্লিষ্ট communication tools। SMS পাঠানো বা ফোন কলের আগে confirmation UI এবং OS permission প্রযোজ্য।
- Notifications / Foreground service / Wake lock — local engine ও reminder task চালু রাখা।
- Receive boot completed — Settings-এর Auto-start toggle চালু করলে reboot বা app update-এর পর engine আবার চালুর চেষ্টা করে; Android/OEM background policy এটি আটকাতে পারে।
- All files access — File Manager-এর broad phone-storage browsing; Android Settings → Special app access → All files access থেকে চালু করতে হবে।
- Modify system settings — screen brightness control-এর জন্য আলাদা special access।
- Battery optimization exemption — দীর্ঘ সময় foreground assistant service চলতে সাহায্য করতে পারে; OS/OEM তবু service বন্ধ করতে পারে।
- Query all packages — installed app listing/launch feature-এর জন্য।
- Android 14 selected-media access — ব্যবহারকারী নির্বাচিত ছবি/ভিডিও access-এর জন্য।

Android 11+ এ broad storage access একটি special app access। File picker-এর মাধ্যমে বেছে নেওয়া ফাইল আলাদাভাবে কাজ করতে পারে। ফোনের Android version, manufacturer ও policy অনুযায়ী কিছু permission বা operation সীমাবদ্ধ হতে পারে।

## ৫. Feature status এবং Android-এর বাস্তব সীমা

**Embedded/native-এ চালু:** AI chat/provider configuration, account/auth, memory, conversation, task/reminder scheduler, optional reboot auto-start, home-screen Open/Stop widget, alarm intent, notification/TTS/vibration, battery/Wi-Fi/device status, location (permission থাকলে), clipboard, volume/brightness, torch, camera access, contacts/SMS/call log/call, app list/launch, file manager, upload/share/open, notes/calendar/events, documents, finance, security utilities, education, smart-home integrations; Android Native TTS, capability-checked Android speech recognition এবং explicit consent-সহ cloud audio transcription।

**পরিবর্তিত implementation:** ভিডিও duration/frame extraction Android `MediaMetadataRetriever` ব্যবহার করে; image enhance-এর জন্য Pillow bundle করা হয়েছে; OCR Tesseract binary না থাকলে AI Vision fallback ব্যবহার করে।

**ভয়েসের বর্তমান সীমা:** dedicated low-power always-on wake-word model নেই; foreground wake phrase-টি recognition-service loop, ২৪/৭ offline detector নয়। এই build-এ cloud neural TTS adapter নেই। Android on-device STT device ও recognition service অনুযায়ী বদলাতে পারে; availability না থাকলে LOCAL_ONLY mode অডিও upload বা online recognizer ব্যবহার করবে না।

**নির্দিষ্ট runtime না থাকায় সীমিত:** FFmpeg ভিত্তিক ভিডিও trim/compress/audio extraction এবং Tesseract offline OCR command bundled নয়। Video frame analysis চালু; audio transcription-এর জন্য upload করা audio বা supported cloud transcription দরকার। AI coding generation/explain/debug/review, project creation, file editing ও ZIP/project handling চালু; কিন্তু arbitrary user code একই app process-এ চালানো নিরাপত্তার কারণে বন্ধ, আর Node/C/C++/Java/Bash compiler runtime APK-তে bundled নয়।

**Background service:** Android 12+ এবং নতুন সংস্করণে battery management, foreground-service start rules, notification permission, user force-stop এবং OEM restrictions-এর কারণে নির্দিষ্ট background task থেমে যেতে পারে। App notification দেখাবে; Settings থেকে Battery usage / Unrestricted allow করলে কিছু ডিভাইসে reliability বাড়তে পারে, তবে OS-এর নিশ্চয়তা নয়।

## ৬. Data, privacy ও network

- Database, uploads, generated files, workspace ও logs app-private internal storage-এ রাখা হয়। Android APK-তে API keys, tokens ও passwords AES-GCM দ্বারা encrypt করে Android Keystore-protected key দিয়ে সংরক্ষণ করা হয়; legacy `.env` secret startup-এ migrate ও verify করার পর plaintext line সরানো হয়। Desktop development fallback-এ `.env` ব্যবহার হয়, সেটি private রাখতে হবে. App uninstall করলে internal data মুছে যেতে পারে; app-এর Backup/Export feature ব্যবহার করে প্রয়োজনীয় ফাইল আলাদা করে রাখুন।
- লোকাল Flask backend কেবল `127.0.0.1:8765`-এ bind করে; LAN-এ expose করা হয়নি।
- AI provider, web search, weather, email ও smart-home service-এ পাঠানো তথ্য সংশ্লিষ্ট provider/service-এর মাধ্যমে যায়। API key কাউকে শেয়ার করবেন না।
- SMS, contacts, call log, location, files এবং camera অত্যন্ত ব্যক্তিগত ডেটা; প্রয়োজন না হলে সংশ্লিষ্ট permission বন্ধ রাখুন।

## ৭. Build troubleshooting

- Gradle sync error: Internet, repository access, AGP 8.6.1 এবং Chaquopy plugin support যাচাই করুন।
- Python 3.13 not found / buildPython error: CodeAssist builder-এ Python 3.13 নেই বা Chaquopy build integration support নেই। Compatible Gradle + Python 3.13 environment ব্যবহার করুন।
- ABI error: `arm64-v8a` প্রধান আধুনিক Android phone ABI; `x86_64` emulator/testing-এর জন্য। পুরনো 32-bit-only device-এর জন্য এই build configured নয়।
- App খুলে backend start না হলে Android app notification ও build/logcat error দেখুন; app data clear করলে local `.env`, database ও workspace মুছে যেতে পারে।
- AI reply না এলে Settings → AI Provider → Advanced-এ **AI পরীক্ষা করুন** চাপুন; এটি প্রতিটি provider আলাদাভাবে পরীক্ষা করে কোনটি কেন ব্যর্থ হয়েছে দেখায়।
- **মডেল নিজে ঠিক হয়:** কোনো provider পুরোনো মডেল বন্ধ করে দিলে (যেমন `gemini-2.0-flash` বা ফ্রি থেকে পেইড হওয়া OpenRouter মডেল) অ্যাপ provider-এর live তালিকা থেকে চালু থাকা মডেল বেছে নেয় এবং Settings-এ সেটি সংরক্ষণ করে। মডেলের ঘর খালি রাখলে বা `auto` লিখলে সবসময় সেরা চালু মডেল ব্যবহার হয়। **🔎 মডেল** বাটনে provider-এর বর্তমান মডেল তালিকা দেখা যায়। OpenRouter-এ শুধু ফ্রি মডেল স্বয়ংক্রিয়ভাবে বাছা হয় (টাকা কাটে না)।

---

**Project version:** 2.1.0 Hybrid Voice + Android Keystore source + GitHub Actions build
**Package:** `com.elu.jarvis`
**Min Android:** API 24 (Android 7.0)
**Target:** API 30 (Android 11)
**Python runtime:** Chaquopy / CPython 3.13


## ৮. Hybrid Voice & Secure Key Vault (2.1.0)

- Voice Settings-এ `AUTO`, `LOCAL_ONLY`, `PREMIUM_CLOUD`, `MANUAL_PROVIDER`, `LOW_POWER` ও `DATA_SAVER` mode রয়েছে। STT engine নির্বাচন capability অনুযায়ী হয়; Android on-device availability সত্য হলে তবেই সেটিকে local বলা হয়।
- Cloud STT audio upload default-এ বন্ধ। ব্যবহারকারী Voice Settings-এ অনুমতি দিলে এবং `LOCAL_ONLY`, `LOW_POWER`, `DATA_SAVER` mode-এর বাইরে থাকলেই uploaded audio `/api/voice/stt` route-এ গ্রহণ হয়।
- Voice preferences backend SQLite settings-এ persist হয়। Profile, speaking speed ও manual override রয়েছে। Bengali/English voice availability Android-এর installed TTS voices-এর ওপর নির্ভর করে।
- Android app-এর API keys ও service tokens `ApiKeyVault`-এ AES-GCM encrypted রাখে; AES key Android Keystore দ্বারা সুরক্ষিত। প্রথম boot-এ পুরোনো `.env` secrets vault-এ write/verify হওয়ার পর file থেকে সরানো হয়।
- No dedicated neural cloud TTS or low-power wake-word model is bundled. Unavailable capability-কে router unavailable হিসেবে দেখায়।

## GitHub Actions build error (exit code 1) — কারণ ও সমাধান (v6)

- **কারণ:** Chaquopy 17.x-এ build মেশিনের Python-এর major.minor ভার্সন অ্যাপের Python (3.13)-এর সমান হতে হয়। `ubuntu-latest`-এ ডিফল্ট Python 3.12, আর workflow-তে `actions/setup-python` (3.13) ছিল না, তাই Gradle কয়েক সেকেন্ডেই fail করত।
- **সমাধান:** নতুন `.github/workflows/build-android.yml`-এ Python 3.13 setup, Gradle 8.7, Android SDK 34 এবং protected GitHub Secrets-ভিত্তিক release signing এবং secrets না থাকলে debug APK build-এর নিরাপদ fallback যোগ করা হয়েছে। `Pillow`, `cryptography`, `lxml` এখন pin করা নেই, যাতে Chaquopy-র Android wheel পাওয়া যায়।
- Android-এর API key vault হলো runtime credential vault; APK signing-এর keystore থেকে এটি আলাদা। Production release-signing-এর জন্য GitHub Secrets-এ নিজের `KEYSTORE_BASE64`, `KEYSTORE_PASSWORD`, `KEY_ALIAS`, `KEY_PASSWORD` দিন। কোনো release signing secret না থাকলে workflow `assembleDebug` চালিয়ে standard Android debug key দিয়ে signed debug APK দেয়; সেটি production release key-এর বিকল্প নয়। Repository-তে কোনো private signing key বা password রাখা হয় না।
- Production APK পুরোনো install-এর ওপর update হবে কেবল একই signing keystore দিয়ে build করলে। Signing key হারালে বা ভিন্ন key ব্যবহার করলে Android install update প্রত্যাখ্যান করতে পারে; নিজের signing key নিরাপদ offline backup-এ রাখুন।
- ZIP-এর ভিতরের `eLu-JaRViS-Android` ফোল্ডারের **ভিতরের ফাইলগুলো** repository-র root-এ রাখুন (যাতে `settings.gradle` ও `.github` সরাসরি root-এ থাকে)।
