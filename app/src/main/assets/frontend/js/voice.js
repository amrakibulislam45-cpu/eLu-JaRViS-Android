/* eLu JaRViS - capability-aware hybrid voice layer.
 * Android on-device STT is used only when Android reports it available.
 * Browser recognition is labelled locality-unknown; uploaded audio requires consent.
 */
const Voice = (() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const defaults = {
    stt: "auto", tts: "auto", lang: "bn-BD", voice: "", rate: 1, pitch: 1,
    autoSpeak: true, wake: false, continuous: false, mode: "AUTO",
    allowCloudAudio: false, profile: "Sweet Companion", speedMode: "auto"
  };
  let stored = {};
  try { stored = JSON.parse(localStorage.getItem("jarvis_voice") || "{}"); } catch { stored = {}; }
  let cfg = Object.assign({}, defaults, stored);
  const listeners = { state: [], voices: [], status: [] };
  const transitions = {
    idle: ["listening", "wake_word_detected", "processing", "thinking", "speaking", "error"],
    listening: ["wake_word_detected", "speech_detected", "recording", "transcribing", "idle", "interrupted", "paused", "error", "fallback"],
    wake_word_detected: ["listening", "recording", "idle", "error", "fallback"],
    speech_detected: ["recording", "transcribing", "idle", "error", "fallback"],
    recording: ["transcribing", "idle", "interrupted", "paused", "error", "fallback"],
    transcribing: ["processing", "thinking", "idle", "fallback", "error"],
    processing: ["thinking", "generating_response", "speaking", "idle", "fallback", "error"],
    thinking: ["generating_response", "speaking", "idle", "fallback", "error"],
    generating_response: ["speaking", "idle", "interrupted", "fallback", "error"],
    speaking: ["interrupted", "paused", "idle", "error", "fallback"],
    interrupted: ["listening", "processing", "idle", "error", "fallback"],
    paused: ["listening", "speaking", "idle", "error", "fallback"],
    fallback: ["listening", "transcribing", "processing", "speaking", "idle", "error"],
    error: ["idle", "listening"]
  };
  let state = "idle", phase = "IDLE";
  let rec = null, wakeRec = null, mediaRec = null, wakeHandler = null;
  let nativeWakeRunning = false, nativeWakeStop = false, nativeSession = false;
  let nativeTtsActive = false, speechResolve = null, saveTimer = null;
  let stateSyncQueue = Promise.resolve();
  let wakeListening = false, wakeUnavailableReason = "";
  let currentEngine = { stt: "not_started", tts: "not_started", processing: "unknown" };
  let capabilities = {
    android_recognition_available: false, android_on_device_available: false,
    native_tts_available: false, browser_recognition_available: !!SR,
    browser_tts_available: !!window.speechSynthesis
  };

  function emit(evt, value) { (listeners[evt] || []).slice().forEach(fn => { try { fn(value); } catch {} }); }
  function on(evt, fn) { (listeners[evt] = listeners[evt] || []).push(fn); return () => { listeners[evt] = (listeners[evt] || []).filter(x => x !== fn); }; }
  function setState(next) {
    next = String(next || "idle").toLowerCase();
    if (!transitions[next]) next = "error";
    if (next !== state && !(transitions[state] || []).includes(next)) {
      console.warn("Rejected voice transition", state, next);
      return false;
    }
    const changed = next !== state;
    state = next; phase = next.toUpperCase();
    if (changed && typeof API !== "undefined" && API?.post) {
      const syncPhase = phase;
      stateSyncQueue = stateSyncQueue.then(() => API.post("/api/voice/state", { state: syncPhase, reason: "frontend voice lifecycle" })).catch(() => {});
    }
    emit("state", state);
    if (state === "idle" && cfg.wake && !wakeRec && !nativeWakeRunning) setTimeout(() => startWake(), 800);
    emit("status", status());
    return true;
  }
  function prefsForServer(p) {
    const out = {};
    const map = { autoSpeak: "auto_speak", allowCloudAudio: "allow_cloud_audio", speedMode: "speed_mode" };
    Object.keys(p || {}).forEach(k => { out[map[k] || k] = p[k]; });
    return out;
  }
  function applyServerPrefs(p) {
    if (!p || typeof p !== "object") return;
    const map = { auto_speak: "autoSpeak", allow_cloud_audio: "allowCloudAudio", speed_mode: "speedMode" };
    const next = {};
    Object.keys(p).forEach(k => { next[map[k] || k] = p[k]; });
    cfg = Object.assign({}, defaults, cfg, next);
    try { localStorage.setItem("jarvis_voice", JSON.stringify(cfg)); } catch {}
  }
  function save(p, options = {}) {
    cfg = Object.assign({}, cfg, p || {});
    cfg.rate = Math.max(.5, Math.min(2, Number(cfg.rate) || 1));
    cfg.pitch = Math.max(.5, Math.min(2, Number(cfg.pitch) || 1));
    try { localStorage.setItem("jarvis_voice", JSON.stringify(cfg)); } catch {}
    emit("status", status());
    if (!options.localOnly) {
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => API.post("/api/voice/settings", { preferences: prefsForServer(cfg) }).catch(() => {}), 250);
    }
  }
  async function persistSettings() {
    clearTimeout(saveTimer); saveTimer = null;
    try { await API.post("/api/voice/settings", { preferences: prefsForServer(cfg) }); return true; }
    catch { return false; }
  }
  async function loadSettings() {
    try {
      const result = await API.get("/api/voice/settings");
      applyServerPrefs(result.preferences);
      await API.post("/api/voice/state", { state: "IDLE", reason: "voice client initialized" });
    } catch { /* local preferences remain usable when the backend is not authenticated yet */ }
    refreshCapabilities();
    return cfg;
  }
  function refreshCapabilities() {
    capabilities = {
      android_recognition_available: false, android_on_device_available: false,
      native_tts_available: false, browser_recognition_available: !!SR,
      browser_tts_available: !!window.speechSynthesis
    };
    if (window.JarvisAndroid && typeof window.JarvisAndroid.getSpeechCapabilities === "function") {
      try { capabilities = Object.assign(capabilities, JSON.parse(window.JarvisAndroid.getSpeechCapabilities() || "{}")); } catch {}
    }
    emit("status", status());
    return capabilities;
  }
  function status() {
    return { state, phase, capabilities: Object.assign({}, capabilities), engine: Object.assign({}, currentEngine),
      mode: cfg.mode, cloudAudioAllowed: !!cfg.allowCloudAudio,
      wakeListening, wakeUnavailableReason };
  }
  function setWakeStatus(active, reason = "") {
    wakeListening = !!active; wakeUnavailableReason = String(reason || "");
    emit("status", status());
  }

  async function chooseEngine(task) {
    // Flush the latest consent/mode choice before asking the backend to route or upload audio.
    await persistSettings();
    refreshCapabilities();
    const request = { task, capabilities, network_available: navigator.onLine !== false, preferences: prefsForServer(cfg) };
    try {
      const result = await API.post("/api/voice/route", request);
      return result.decision;
    } catch {
      // Conservative client fallback for a desktop or an older installed backend.
      if (task === "stt") {
        if (cfg.mode === "LOCAL_ONLY") {
          if (capabilities.android_on_device_available) return { available: true, engine: "android_on_device", processing: "local" };
          return { available: false, reason: "LOCAL_ONLY সক্রিয়; on-device STT নেই" };
        }
        const cloudPermitted = !!cfg.allowCloudAudio && !["LOCAL_ONLY", "LOW_POWER", "DATA_SAVER"].includes(cfg.mode);
        if (cfg.mode === "PREMIUM_CLOUD" || cfg.stt === "cloud") {
          return cloudPermitted && navigator.onLine ? { available: true, engine: "cloud_transcription", processing: "cloud" } : { available: false, reason: "Cloud audio permission বা অনুমোদিত mode/network নেই" };
        }
        if (cfg.stt === "android" || (cfg.stt === "auto" && capabilities.android_recognition_available)) {
          if (capabilities.android_on_device_available) return { available: true, engine: "android_on_device", processing: "local" };
          return cloudPermitted && capabilities.android_recognition_available ? { available: true, engine: "android_speech_recognizer", processing: "unknown" } : { available: false, reason: "Android recognizer-এর locality নিশ্চিত নয়; cloud-audio consent দরকার" };
        }
        if ((cfg.stt === "browser" || cfg.stt === "auto") && SR)
          return cloudPermitted ? { available: true, engine: "browser_speech_recognition", processing: "unknown" } : { available: false, reason: "Browser recognition-এর locality নিশ্চিত নয়; cloud-audio consent দরকার" };
        return { available: false, reason: "STT engine নেই" };
      }
      if (task === "tts") {
        if (cfg.mode === "PREMIUM_CLOUD") return { available: false, reason: "এই build-এ cloud neural TTS adapter নেই" };
        if (["LOCAL_ONLY", "LOW_POWER", "DATA_SAVER"].includes(cfg.mode) || cfg.tts === "native")
          return capabilities.native_tts_available ? { available: true, engine: "android_native_tts", processing: "local" } : { available: false, reason: "এই mode-এ native local TTS দরকার, কিন্তু উপলভ্য নয়" };
        if (cfg.tts === "auto" && capabilities.native_tts_available) return { available: true, engine: "android_native_tts", processing: "local" };
        return { available: !!window.speechSynthesis && cfg.tts !== "native", engine: "browser_speech_synthesis", processing: "local_or_device_service" };
      }
      return { available: false, reason: "অজানা voice task" };
    }
  }

  /* ---------------- Speech recognition ---------------- */
  function listenBrowser(onInterim) {
    return new Promise((resolve, reject) => {
      if (!SR) return reject(new Error("এই ব্রাউজারে Speech Recognition নেই।"));
      stopWake(true);
      rec = new SR(); rec.lang = cfg.lang; rec.interimResults = true; rec.maxAlternatives = 1; rec.continuous = false;
      let finalText = "", settled = false;
      const finish = (err, text) => { if (settled) return; settled = true; rec = null; err ? reject(err) : resolve(String(text || "").trim()); };
      rec.onresult = e => {
        let interim = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          if (e.results[i].isFinal) finalText += e.results[i][0].transcript; else interim += e.results[i][0].transcript;
        }
        onInterim && onInterim(finalText + interim);
      };
      rec.onerror = e => {
        const map = { "not-allowed": "মাইক্রোফোন অনুমতি দেওয়া হয়নি", "no-speech": "কোনো কথা শোনা যায়নি", network: "Speech সার্ভিসের জন্য ইন্টারনেট লাগতে পারে" };
        finish(new Error(map[e.error] || e.error || "Speech recognition ব্যর্থ হয়েছে"));
      };
      rec.onend = () => finish(null, finalText);
      try { rec.start(); } catch (e) { finish(e); }
    });
  }
  async function listenAndroid(onInterim, preferOffline = false) {
    if (!window.JarvisAndroid || (typeof window.JarvisAndroid.startSpeechRecognitionWithOptions !== "function" &&
        typeof window.JarvisAndroid.startSpeechRecognition !== "function"))
      throw new Error("Android SpeechRecognizer bridge নেই।");
    return new Promise((resolve, reject) => {
      let settled = false; nativeSession = true;
      const finish = (error, text) => {
        if (settled) return; settled = true; nativeSession = false;
        window.removeEventListener("jarvis-native-speech", handler);
        error ? reject(new Error(error)) : resolve(String(text || "").trim());
      };
      const handler = event => {
        const d = event.detail || {};
        if (["partial", "result"].includes(d.type)) onInterim && onInterim(d.text || "");
        if (d.final) {
          if (d.type === "error") finish(d.text || "Speech recognition ব্যর্থ হয়েছে");
          else if (d.type === "cancelled") finish(null, "");
          else finish(null, d.text || "");
        }
      };
      window.addEventListener("jarvis-native-speech", handler);
      try {
        if (typeof window.JarvisAndroid.startSpeechRecognitionWithOptions === "function")
          window.JarvisAndroid.startSpeechRecognitionWithOptions(cfg.lang, !!preferOffline);
        else window.JarvisAndroid.startSpeechRecognition(cfg.lang);
      } catch (e) { finish(e.message || String(e)); }
    });
  }
  function listenCloud(maxMs = 15000) {
    return new Promise(async (resolve, reject) => {
      if (!cfg.allowCloudAudio || cfg.mode === "LOCAL_ONLY") return reject(new Error("Cloud-এ অডিও পাঠানোর অনুমতি চালু করা নেই।"));
      if (!navigator.mediaDevices?.getUserMedia || !window.MediaRecorder) return reject(new Error("এই ডিভাইসে audio recording সমর্থিত নয়।"));
      let stream, ctx, mediaRecLocal, iv;
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } }); }
      catch { return reject(new Error("মাইক্রোফোন অনুমতি দেওয়া হয়নি")); }
      const chunks = [];
      try {
        mediaRecLocal = new MediaRecorder(stream); mediaRec = mediaRecLocal;
        mediaRecLocal.ondataavailable = e => { if (e.data.size) chunks.push(e.data); };
        const AudioCtx = window.AudioContext || window.webkitAudioContext;
        ctx = new AudioCtx(); const src = ctx.createMediaStreamSource(stream), an = ctx.createAnalyser();
        an.fftSize = 512; src.connect(an);
        const buf = new Uint8Array(an.fftSize); let silentSince = null, spoke = false; const t0 = Date.now();
        const stopRec = () => { clearInterval(iv); if (mediaRecLocal && mediaRecLocal.state !== "inactive") mediaRecLocal.stop(); };
        iv = setInterval(() => {
          an.getByteTimeDomainData(buf);
          let peak = 0; for (let i = 0; i < buf.length; i++) peak = Math.max(peak, Math.abs(buf[i] - 128));
          Voice.level = peak / 128;
          if (peak > 12) { spoke = true; silentSince = null; } else if (spoke && !silentSince) silentSince = Date.now();
          if ((silentSince && Date.now() - silentSince > 1400) || Date.now() - t0 > maxMs) stopRec();
        }, 100);
        mediaRecLocal.onstop = async () => {
          clearInterval(iv); stream.getTracks().forEach(t => t.stop()); if (ctx) ctx.close();
          mediaRec = null; Voice.level = 0; Voice._stopRecording = null;
          const blob = new Blob(chunks, { type: chunks[0]?.type || "audio/webm" });
          if (blob.size < 2000) return resolve("");
          try {
            setState("transcribing");
            const result = await API.upload("/api/voice/stt", { file: new File([blob], "voice.webm", { type: blob.type }), language: cfg.lang.slice(0, 2) });
            currentEngine.stt = result.engine || "cloud_transcription"; currentEngine.processing = "cloud";
            resolve((result.text || "").trim());
          } catch (e) { reject(e); }
        };
        mediaRecLocal.onerror = () => { clearInterval(iv); stream.getTracks().forEach(t => t.stop()); if (ctx) ctx.close(); reject(new Error("Audio recording ব্যর্থ হয়েছে")); };
        mediaRecLocal.start(); Voice._stopRecording = stopRec;
      } catch (e) {
        clearInterval(iv); stream.getTracks().forEach(t => t.stop()); if (ctx) try { ctx.close(); } catch {}
        reject(e);
      }
    });
  }
  async function listen(onInterim) {
    stopWake(true);
    if (state === "speaking") stopSpeaking();
    const decision = await chooseEngine("stt");
    if (!decision?.available) {
      setState("error"); setState("idle");
      throw new Error(decision?.reason || "উপযুক্ত speech recognition engine নেই");
    }
    setState("listening");
    try {
      let text;
      if (["android_on_device", "android_speech_recognizer"].includes(decision.engine)) {
        currentEngine.stt = decision.engine; currentEngine.processing = decision.processing;
        text = await listenAndroid(onInterim, decision.engine === "android_on_device" || cfg.mode === "LOCAL_ONLY");
      } else if (decision.engine === "browser_speech_recognition") {
        currentEngine.stt = decision.engine; currentEngine.processing = "unknown";
        text = await listenBrowser(onInterim);
      } else if (decision.engine === "cloud_transcription") {
        currentEngine.stt = decision.engine; currentEngine.processing = "cloud";
        setState("recording"); text = await listenCloud();
      } else throw new Error("নির্বাচিত STT adapter এই build-এ চালু নেই");
      if (state !== "transcribing" && state !== "idle") setState("transcribing");
      return text;
    } catch (e) {
      setState("error"); throw e;
    } finally {
      if (state !== "idle") setState("idle");
      if (cfg.wake) setTimeout(startWake, 800);
    }
  }
  function stopListening() {
    if (rec) try { rec.stop(); } catch {}
    if (Voice._stopRecording) try { Voice._stopRecording(); } catch {}
    if (nativeSession && window.JarvisAndroid?.cancelSpeechRecognition) {
      try { window.JarvisAndroid.cancelSpeechRecognition(); } catch {}
    }
    if (state === "listening" || state === "recording" || state === "transcribing") setState("idle");
  }

  /* ---------------- Speech synthesis ---------------- */
  function clean(text) {
    return String(text).replace(/```[\s\S]*?```/g, " কোড ব্লক। ").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/https?:\/\/\S+/g, "").replace(/[#*_`>|]/g, "").replace(/\n+/g, ". ").slice(0, 4000);
  }
  function voices() { return window.speechSynthesis ? speechSynthesis.getVoices() : []; }
  function pickVoice(text) {
    const all = voices(); if (!all.length) return null;
    if (cfg.voice) { const chosen = all.find(v => v.name === cfg.voice); if (chosen) return chosen; }
    const bn = /[\u0980-\u09FF]/.test(text);
    const lang = bn ? "bn" : (cfg.lang.startsWith("bn") ? "en" : cfg.lang.slice(0, 2));
    return all.find(v => v.lang.replace("_", "-").toLowerCase().startsWith(lang)) || all.find(v => v.lang.startsWith(bn ? "bn" : "en")) || null;
  }
  function adaptiveRate(text, intent = "auto") {
    if (cfg.speedMode === "slow") return .8;
    if (cfg.speedMode === "normal") return 1;
    if (cfg.speedMode === "fast") return 1.2;
    if (cfg.speedMode === "custom") return +cfg.rate;
    const lc = String(text || "").toLowerCase();
    if (["important", "instruction", "complex", "emotional"].includes(intent) || /(সতর্কতা|সাবধান|গুরুত্বপূর্ণ|warning|important)/i.test(lc)) return .88;
    if (["quick", "command"].includes(intent)) return 1.14;
    if (intent === "story") return .94;
    return String(text || "").length > 700 ? .94 : 1;
  }
  const profileSettings = {
    "Sweet Companion": { pitch: 1.08 }, "Cute Friendly": { pitch: 1.14 },
    "Warm Natural": { pitch: 1.02 }, "Calm and Relaxed": { pitch: .96 },
    "Elegant Premium": { pitch: 1.0 }, "Professional Assistant": { pitch: .96 },
    "Energetic Assistant": { pitch: 1.12 }, "Serious and Focused": { pitch: .9 },
    "Gentle Night Voice": { pitch: .92 }, "Clear Instructional Voice": { pitch: .98 }
  };
  async function speak(text, intent = "auto") {
    const spoken = clean(text); if (!spoken.trim()) return;
    if (state === "listening" || state === "recording") stopListening();
    stopSpeaking();
    const decision = await chooseEngine("tts");
    if (!decision?.available) { toast(decision?.reason || "TTS engine উপলভ্য নয়", "error"); return; }
    const rate = adaptiveRate(spoken, intent), profile = profileSettings[cfg.profile] || {};
    const pitch = cfg.pitch !== 1 ? Math.max(.5, Math.min(2, +cfg.pitch)) : (profile.pitch || 1);
    currentEngine.tts = decision.engine; currentEngine.processing = decision.processing;
    if (decision.engine === "android_native_tts") {
      nativeTtsActive = true; setState("speaking");
      try { await API.post("/api/voice/tts", { text: spoken, lang: cfg.lang, rate, pitch }); }
      catch (e) { toast(e.message, "error"); }
      finally { nativeTtsActive = false; if (state === "speaking") setState("idle"); }
      return;
    }
    if (!window.speechSynthesis) throw new Error("Browser Speech Synthesis নেই");
    return new Promise((resolve, reject) => {
      const parts = spoken.match(/[^.!?।\n]{1,220}[.!?।]?/g) || [spoken];
      const selected = pickVoice(spoken);
      let settled = false;
      speechResolve = () => { if (settled) return; settled = true; speechResolve = null; setState("idle"); resolve(); };
      parts.forEach((part, i) => {
        const utterance = new SpeechSynthesisUtterance(part);
        if (selected) { utterance.voice = selected; utterance.lang = selected.lang; }
        else utterance.lang = /[\u0980-\u09FF]/.test(spoken) ? "bn-BD" : "en-US";
        utterance.rate = rate; utterance.pitch = pitch;
        if (i === 0) utterance.onstart = () => setState("speaking");
        if (i === parts.length - 1) {
          utterance.onend = () => speechResolve?.();
          utterance.onerror = e => { if (speechResolve) { speechResolve = null; setState("idle"); reject(new Error(e.error || "Speech playback failed")); } };
        }
        speechSynthesis.speak(utterance);
      });
    });
  }
  function stopSpeaking() {
    if (window.speechSynthesis) speechSynthesis.cancel();
    if (speechResolve) { const done = speechResolve; speechResolve = null; done(); }
    if (nativeTtsActive) API.post("/api/voice/stop", {}).catch(() => {});
    nativeTtsActive = false;
    if (state === "speaking") { setState("interrupted"); setState("idle"); }
  }

  /* ---------------- Foreground-only wake phrase ---------------- */
  const WAKE = /(jarvis|জার্ভিস|জারভিস|জার্বিস|জাভিস)/i;
  function startWake(handler) {
    if (handler) wakeHandler = handler;
    if (!cfg.wake || wakeRec || nativeWakeRunning || state !== "idle" || document.hidden) return false;
    // Wake phrase is not falsely advertised as an offline always-on detector.
    const hasLocalAndroidWake = capabilities.android_on_device_available && capabilities.android_recognition_available &&
      !!(window.JarvisAndroid?.startSpeechRecognitionWithOptions || window.JarvisAndroid?.startSpeechRecognition);
    const cloudWakeAllowed = !!cfg.allowCloudAudio && !["LOCAL_ONLY", "LOW_POWER", "DATA_SAVER"].includes(cfg.mode);
    const localityPermitted = hasLocalAndroidWake || cloudWakeAllowed;
    if (!localityPermitted) {
      setWakeStatus(false, "Wake phrase-এর জন্য নিশ্চিত local engine অথবা cloud-audio consent দরকার"); return false;
    }
    setWakeStatus(false);
    if (capabilities.android_recognition_available &&
        (window.JarvisAndroid?.startSpeechRecognitionWithOptions || window.JarvisAndroid?.startSpeechRecognition) &&
        (capabilities.android_on_device_available || !SR)) {
      nativeWakeRunning = true; nativeWakeStop = false; setWakeStatus(true);
      (async () => {
        while (!nativeWakeStop && cfg.wake && state === "idle" && !document.hidden) {
          let heard = "";
          try { heard = await listenAndroid(null, capabilities.android_on_device_available || cfg.mode === "LOCAL_ONLY"); } catch {}
          if (nativeWakeStop || !cfg.wake || document.hidden) break;
          if (WAKE.test(heard)) {
            const command = heard.split(WAKE).pop().trim(); nativeWakeStop = true;
            if (wakeHandler) wakeHandler(command); break;
          }
          await new Promise(resolve => setTimeout(resolve, 450));
        }
        nativeWakeRunning = false; setWakeStatus(false);
        if (cfg.wake && !document.hidden && state === "idle" && !nativeWakeStop) setTimeout(() => startWake(), 700);
      })();
      return true;
    }
    if (!SR) { setWakeStatus(false, "Compatible recognition engine নেই"); return false; }
    wakeRec = new SR(); wakeRec.lang = cfg.lang; wakeRec.continuous = true; wakeRec.interimResults = false;
    wakeRec.onresult = e => {
      const spoken = e.results[e.results.length - 1][0].transcript;
      if (WAKE.test(spoken)) { const command = spoken.split(WAKE).pop().trim(); stopWake(true); wakeHandler && wakeHandler(command); }
    };
    wakeRec.onend = () => { wakeRec = null; setWakeStatus(false); if (cfg.wake && state === "idle" && !document.hidden) setTimeout(startWake, 700); };
    wakeRec.onerror = () => { setWakeStatus(false); };
    try { wakeRec.start(); setWakeStatus(true); return true; } catch { wakeRec = null; setWakeStatus(false, "Wake phrase recognizer চালু করা যায়নি"); return false; }
  }
  function stopWake(temporary = false) {
    if (wakeRec) { wakeRec.onend = null; try { wakeRec.stop(); } catch {} wakeRec = null; }
    setWakeStatus(false);
    if (nativeWakeRunning) {
      nativeWakeStop = true;
      if (nativeSession && window.JarvisAndroid?.cancelSpeechRecognition) try { window.JarvisAndroid.cancelSpeechRecognition(); } catch {}
    }
    if (!temporary) save({ wake: false });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.hidden) stopWake(true);
    else if (cfg.wake) setTimeout(() => startWake(), 1200);
  });
  if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => emit("voices", voices());

  return {
    get cfg() { return cfg; }, get state() { return state; }, get phase() { return phase; },
    get capabilities() { return Object.assign({}, capabilities); }, get engine() { return Object.assign({}, currentEngine); },
    get level() { return this._level || 0; }, set level(v) { this._level = v; },
    get supported() { return !!SR || !!capabilities.android_recognition_available; },
    on, save, loadSettings, status, refreshCapabilities, chooseEngine, adaptiveRate,
    listen, stopListening, speak, stopSpeaking, voices, startWake, stopWake, setState
  };
})();
