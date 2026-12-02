# eLu JaRViS — Feature Inventory / Android Port Notes

এই তালিকাটি মূল ZIP-এর backend service, REST route এবং frontend view ধরে তৈরি। মূল app UI ও service module-গুলো project-এ রাখা হয়েছে; নিচে কেবল যেসব feature-এর platform implementation বদলেছে বা native runtime limitation আছে তা স্পষ্ট করা হলো।

| Feature area | মূল module / route group | Standalone Android implementation |
|---|---|---|
| AI chat, multi-provider, tool-agent loop | `llm.py`, `agent.py`, `/api/chat` | Embedded Flask/Python; Gemini, Groq, OpenRouter, OpenAI-compatible configuration; Ollama endpoint can be configured but engine/model must run separately |
| Login, PIN/password, session, pending action approval | `auth.py`, `/api/auth/*`, `/api/pending/*` | App-private SQLite + Flask session; preserved |
| Conversation history, summary | `database.py`, `/api/conversations/*` | App-private SQLite; preserved |
| Memory, preferences, export/search | `memory.py`, `/api/memory/*` | Preserved |
| Hybrid voice input/output | `voice.js`, `services/voice.py`, `/api/voice/*` | Guarded voice state machine; verified on-device Android STT when available; Android/browser recognition only when locality policy permits; cloud audio upload needs explicit consent; Android Native TTS / browser speech synthesis; adaptive rate and 10 selectable profiles |
| Web search, page reading, research, news, weather, world time | `web.py`, `/api/search`, `/api/research`, `/api/weather`, `/api/worldtime` | Preserved; online services need internet and configured provider |
| Tasks, routines, reminders, recurring schedule | `scheduler.py`, `/api/tasks`, `/api/reminders`, `/api/automations` | In-process scheduler under foreground service; optional native reboot auto-start toggle; OS battery/force-stop restrictions apply |
| Alarm | `/api/alarm` | Android `AlarmClock` intent opens native Clock app |
| Notes, calendar events, ICS export, daily reports, time parsing | `database.py`, `/api/notes`, `/api/events`, `/api/report`, `/api/parse-time` | Preserved |
| File manager, search, organize, recycle bin, upload/open/share | `files.py`, `/api/files/*` | App-private + shared external storage; All files access special permission required for broad storage traversal |
| Document read/analyze/create | `documents.py`, `/api/documents/*` | PDF/DOCX/XLSX/PPTX generation/analysis with bundled Python packages |
| Image vision, compare, OCR, enhancement, image generation | `media.py`, `/api/vision/*`, `/api/image/generate` | AI vision and compare preserved; Pillow bundled; OCR uses AI Vision when Tesseract is absent; remote image generation needs internet |
| Camera capture | `views-tools.js`, `/api/camera/capture` | WebView camera through Android Camera/Microphone permission; gallery picker |
| Video analysis / script | `media.py`, `/api/video/*` | Native `MediaMetadataRetriever` extracts video duration and frames; cloud transcription supports uploaded audio. FFmpeg audio extraction/trim/compress not bundled |
| Coding assistant, fix, code runner, project editor, ZIP, tests | `coding.py`, `/api/code/*` | AI generation/review/debug, multi-file project editor and ZIP preserved; restricted Python preview interpreter enabled; Node/C/C++/Java/Bash compilers and full project test runner not bundled |
| Education/tutor/quiz/score/progress | `education.py`, `/api/edu/*` | Preserved |
| Smart home / Home Assistant / Tasmota / Shelly / ESPHome / HTTP | `smarthome.py`, `/api/devices/*` | Preserved; external device server/network required |
| Automation rules & logs | `scheduler.py`, `/api/automations/*` | Preserved, but app foreground process must remain active for local triggers |
| Calculator, unit conversion, finance helpers | `calc.py`, `/api/calc/*` | Preserved |
| Income/expense, budget, reports, export, data analysis | `finance.py`, `/api/expenses/*`, `/api/data/*` | Preserved |
| SMS, contacts, call log, phone call, email | `comms.py`, `/api/sms/*`, `/api/contacts`, `/api/email/*` | SMS/contact/call functions use Android native ContentResolver/SmsManager/Intent; email IMAP/SMTP remains provider-based |
| System/device info, app list/launch, battery, Wi-Fi, location, torch, volume, brightness, clipboard, TTS, notification, vibration, wake lock, home-screen quick widget | `device.py`, `tools.py`, `android_native.py` | Native Android Java bridge; in-app permission dashboard, runtime/special access request, optional boot auto-start, Open/Stop home-screen widget, and feature-specific OS permission checks |
| Password generator, phishing/link analysis, file checks, encrypted vault, backup/wipe | `security.py`, `/api/security/*` | Preserved; `cryptography` bundled |
| Profile, assistant style, AI providers, configuration | `views-core.js`, `/api/settings` | Preserved; non-secret settings in app-private `.env`; Android API keys/tokens/passwords encrypted with AES-GCM using Android Keystore key |

## Explicit limitations (not hidden)

1. Android does not supply a desktop-style shell/compiler stack. Arbitrary code execution was not ported to an unsafe in-process shell. The APK includes a restricted Python AST preview (basic arithmetic, variables, print, bounded loops and common pure functions) with no imports, filesystem, network or OS access. Other languages remain available for AI generation/review and project editing, but not local compilation/execution.
2. FFmpeg is not packaged. Video metadata/frame analysis works via Android MediaMetadataRetriever; FFmpeg-dependent audio extraction, trimming and compression remain unavailable in this build.
3. Tesseract is not packaged. Image OCR falls back to the configured AI vision service; offline OCR is therefore not guaranteed.
4. Android may restrict SMS/call-log access, background execution, location, all-files access, and special settings depending on Android version/manufacturer. Permission declaration alone cannot override Android system policy.
5. AI providers, web research, email, smart-home and image generation require network access and valid credentials/configuration unless an accessible local service is configured. Ollama settings remain available, but its engine and model are not included in the APK.
6. Reboot auto-start is optional and can still be denied by Android/OEM background-start policies; force-stop may disable scheduled restart until the user opens the app again.
7. There is no dedicated low-power wake-word model in this build. The foreground wake phrase loop relies on the available recognition service and is not a 24/7 offline detector.
8. Premium cloud neural TTS is not integrated. The router reports it as unavailable rather than silently substituting a local engine.
9. Android Keystore migration and encrypted read/write require an actual Android device or emulator; desktop tests exercise only the development fallback.
10. This source remains `targetSdk 30`; upgrading target SDK and foreground-service declarations requires a separate Android 14+ runtime verification pass.
