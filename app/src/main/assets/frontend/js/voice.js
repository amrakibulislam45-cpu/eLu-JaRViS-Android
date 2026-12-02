/* eLu JaRViS - Voice engine
 * Speech-to-Text engines:
 *   browser : Chrome Web Speech API (fast, live text, needs internet, supports Bangla bn-BD)
 *   android : native Android SpeechRecognizer
 *   cloud   : records audio in the browser -> Whisper (Groq FREE) / Gemini on the server
 * Text-to-Speech: browser speechSynthesis (choose any installed voice) or Android native Text-to-Speech bridge.
 * Wake word: continuous listening for "Jarvis / জার্ভিস" while the app is open on screen.
 */
const Voice = (() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  const defaults = { stt: SR ? "browser" : "cloud", lang: "bn-BD", tts: "browser", voice: "", rate: 1, pitch: 1, autoSpeak: true, wake: false, continuous: false };
  let cfg = Object.assign({}, defaults, JSON.parse(localStorage.getItem("jarvis_voice") || "{}"));
  const listeners = { state: [] };
  let state = "idle"; // idle | listening | thinking | speaking
  let rec = null, wakeRec = null, mediaRec = null, wakeHandler = null, nativeWakeRunning = false, nativeWakeStop = false;

  function setState(s) { state = s; listeners.state.forEach(f => f(s)); if (s === "idle" && cfg.wake && !wakeRec && !nativeWakeRunning) setTimeout(() => startWake(), 800); }
  function on(evt, fn) { (listeners[evt] = listeners[evt] || []).push(fn); }
  function save(p) { cfg = Object.assign(cfg, p); localStorage.setItem("jarvis_voice", JSON.stringify(cfg)); }

  /* ---------- Speech to text ---------- */
  function listenBrowser(onInterim) {
    return new Promise((resolve, reject) => {
      if (!SR) return reject(new Error("এই ব্রাউজারে Speech Recognition নেই। Chrome ব্যবহার করুন অথবা Settings-এ 'android' বা 'cloud' ইঞ্জিন বেছে নিন।"));
      stopWake(true);
      rec = new SR();
      rec.lang = cfg.lang; rec.interimResults = true; rec.maxAlternatives = 1; rec.continuous = false;
      let finalText = "";
      rec.onresult = e => {
        let interim = "";
        for (let i = e.resultIndex; i < e.results.length; i++) {
          if (e.results[i].isFinal) finalText += e.results[i][0].transcript; else interim += e.results[i][0].transcript;
        }
        onInterim && onInterim(finalText + interim);
      };
      rec.onerror = e => {
        const map = { "not-allowed": "মাইক্রোফোন অনুমতি দেওয়া হয়নি", "no-speech": "কোনো কথা শোনা যায়নি", network: "Speech সার্ভিসের জন্য ইন্টারনেট লাগবে" };
        reject(new Error(map[e.error] || e.error));
      };
      rec.onend = () => { rec = null; resolve(finalText.trim()); };
      rec.start();
    });
  }

  async function listenAndroid(onInterim) {
    // Prefer Android's native SpeechRecognizer so this works even when WebView lacks Web Speech API.
    if (window.JarvisAndroid && typeof window.JarvisAndroid.startSpeechRecognition === "function") {
      return new Promise((resolve, reject) => {
        let settled = false;
        const finish = (error, text) => {
          if (settled) return;
          settled = true;
          window.removeEventListener("jarvis-native-speech", handler);
          if (error) reject(new Error(error)); else resolve(String(text || "").trim());
        };
        const handler = event => {
          const d = event.detail || {};
          if (d.type === "partial" || d.type === "result") onInterim && onInterim(d.text || "");
          if (d.final) {
            if (d.type === "error") finish(d.text || "Speech recognition ব্যর্থ হয়েছে");
            else finish(null, d.text || "");
          }
        };
        window.addEventListener("jarvis-native-speech", handler);
        try { window.JarvisAndroid.startSpeechRecognition(cfg.lang); }
        catch (e) { finish(e.message || String(e)); }
      });
    }
    if (!SR) throw new Error("Native Android Speech Recognition নেই। Settings-এ Cloud Whisper বেছে নিন।");
    return listenBrowser(onInterim);
  }

  function listenCloud(maxMs = 15000) {
    return new Promise(async (resolve, reject) => {
      let stream;
      try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
      catch { return reject(new Error("মাইক্রোফোন অনুমতি দেওয়া হয়নি")); }
      const chunks = [];
      mediaRec = new MediaRecorder(stream);
      mediaRec.ondataavailable = e => e.data.size && chunks.push(e.data);
      // auto-stop on silence
      const ctx = new AudioContext(), src = ctx.createMediaStreamSource(stream), an = ctx.createAnalyser();
      an.fftSize = 512; src.connect(an);
      const buf = new Uint8Array(an.fftSize); let silentSince = null, spoke = false; const t0 = Date.now();
      const iv = setInterval(() => {
        an.getByteTimeDomainData(buf);
        const level = Math.max(...buf.map(v => Math.abs(v - 128)));
        Voice.level = level / 128;
        if (level > 12) { spoke = true; silentSince = null; } else if (spoke && !silentSince) silentSince = Date.now();
        if ((silentSince && Date.now() - silentSince > 1500) || Date.now() - t0 > maxMs) stopRec();
      }, 100);
      function stopRec() { clearInterval(iv); if (mediaRec && mediaRec.state !== "inactive") mediaRec.stop(); }
      mediaRec.onstop = async () => {
        stream.getTracks().forEach(t => t.stop()); ctx.close(); mediaRec = null; Voice.level = 0;
        const blob = new Blob(chunks, { type: chunks[0]?.type || "audio/webm" });
        if (blob.size < 2000) return resolve("");
        try {
          const r = await API.upload("/api/voice/stt", { file: new File([blob], "voice.webm", { type: blob.type }), language: cfg.lang.slice(0, 2) });
          resolve((r.text || "").trim());
        } catch (e) { reject(e); }
      };
      mediaRec.start();
      Voice._stopRecording = stopRec;
    });
  }

  async function listen(onInterim) {
    stopWake(true);
    stopSpeaking();                      // barge-in: new command interrupts speech
    setState("listening");
    try {
      const engine = cfg.stt;
      const text = engine === "android" ? await listenAndroid(onInterim) : engine === "cloud" ? await listenCloud() : await listenBrowser(onInterim);
      return text;
    } finally {
      setState("idle");
      if (cfg.wake) setTimeout(startWake, 800);
    }
  }

  function stopListening() {
    if (rec) try { rec.stop(); } catch {}
    if (Voice._stopRecording) Voice._stopRecording();
    if (window.JarvisAndroid && typeof window.JarvisAndroid.cancelSpeechRecognition === "function") {
      try { window.JarvisAndroid.cancelSpeechRecognition(); } catch {}
    }
  }

  /* ---------- Text to speech ---------- */
  function clean(text) {
    return String(text).replace(/```[\s\S]*?```/g, " কোড ব্লক। ").replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
      .replace(/https?:\/\/\S+/g, "").replace(/[#*_`>|]/g, "").replace(/\n+/g, ". ").slice(0, 4000);
  }
  function voices() { return window.speechSynthesis ? speechSynthesis.getVoices() : []; }
  function pickVoice(text) {
    const vs = voices(); if (!vs.length) return null;
    if (cfg.voice) { const v = vs.find(v => v.name === cfg.voice); if (v) return v; }
    const bn = /[\u0980-\u09FF]/.test(text);
    return vs.find(v => v.lang.replace("_", "-").startsWith(bn ? "bn" : cfg.lang.startsWith("bn") ? "en" : cfg.lang.slice(0, 2))) ||
           vs.find(v => v.lang.startsWith(bn ? "bn" : "en")) || null;
  }
  function speak(text) {
    const t = clean(text);
    if (!t.trim()) return Promise.resolve();
    stopSpeaking();
    if (cfg.tts === "native" || !window.speechSynthesis) {
      setState("speaking");
      return API.post("/api/voice/tts", { text: t, rate: cfg.rate }).catch(e => toast(e.message, "error")).finally(() => setState("idle"));
    }
    return new Promise(resolve => {
      const parts = t.match(/[^.!?।\n]{1,220}[.!?।]?/g) || [t];
      const v = pickVoice(t);
      parts.forEach((p, i) => {
        const u = new SpeechSynthesisUtterance(p);
        if (v) { u.voice = v; u.lang = v.lang; } else u.lang = /[\u0980-\u09FF]/.test(t) ? "bn-BD" : "en-US";
        u.rate = +cfg.rate; u.pitch = +cfg.pitch;
        if (i === 0) u.onstart = () => setState("speaking");
        if (i === parts.length - 1) u.onend = u.onerror = () => { setState("idle"); resolve(); };
        speechSynthesis.speak(u);
      });
    });
  }
  function stopSpeaking() { if (window.speechSynthesis) speechSynthesis.cancel(); if (state === "speaking") setState("idle"); }

  /* ---------- Wake word ---------- */
  const WAKE = /(jarvis|জার্ভিস|জারভিস|জার্বিস|জাভিস)/i;
  function startWake(handler) {
    if (handler) wakeHandler = handler;
    if (!cfg.wake || wakeRec || nativeWakeRunning || state !== "idle" || document.hidden) return;
    if (!SR && window.JarvisAndroid && typeof window.JarvisAndroid.startSpeechRecognition === "function") {
      nativeWakeRunning = true; nativeWakeStop = false;
      (async () => {
        while (!nativeWakeStop && cfg.wake && state === "idle" && !document.hidden) {
          let heard = "";
          try { heard = await listenAndroid(); } catch {}
          if (nativeWakeStop || !cfg.wake || document.hidden) break;
          if (WAKE.test(heard)) {
            const command = heard.split(WAKE).pop().trim();
            nativeWakeStop = true;
            if (wakeHandler) wakeHandler(command);
            break;
          }
          await new Promise(resolve => setTimeout(resolve, 350));
        }
        nativeWakeRunning = false;
        if (cfg.wake && !document.hidden && state === "idle" && !nativeWakeStop) setTimeout(() => startWake(), 600);
      })();
      return;
    }
    if (!SR) return;
    wakeRec = new SR();
    wakeRec.lang = cfg.lang; wakeRec.continuous = true; wakeRec.interimResults = false;
    wakeRec.onresult = e => {
      const t = e.results[e.results.length - 1][0].transcript;
      if (WAKE.test(t)) {
        const cmd = t.split(WAKE).pop().trim();
        stopWake(true);
        wakeHandler && wakeHandler(cmd);
      }
    };
    wakeRec.onend = () => { wakeRec = null; if (cfg.wake && state === "idle") setTimeout(startWake, 600); };
    wakeRec.onerror = () => {};
    try { wakeRec.start(); } catch { wakeRec = null; }
  }
  function stopWake(temp) {
    if (wakeRec) { wakeRec.onend = null; try { wakeRec.stop(); } catch {} wakeRec = null; }
    if (nativeWakeRunning) {
      nativeWakeStop = true;
      if (window.JarvisAndroid && typeof window.JarvisAndroid.cancelSpeechRecognition === "function") {
        try { window.JarvisAndroid.cancelSpeechRecognition(); } catch {}
      }
    }
    if (!temp) save({ wake: false });
  }
  document.addEventListener("visibilitychange", () => { if (document.hidden) stopWake(true); else if (cfg.wake) setTimeout(() => startWake(), 1200); });

  if (window.speechSynthesis) speechSynthesis.onvoiceschanged = () => listeners.voices?.forEach(f => f());

  return {
    get cfg() { return cfg; }, get state() { return state; }, level: 0, supported: !!SR || !!(window.JarvisAndroid && window.JarvisAndroid.startSpeechRecognition),
    on, save, listen, stopListening, speak, stopSpeaking, voices, startWake, stopWake, setState,
  };
})();
