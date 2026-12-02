/* eLu JaRViS - Core views: Home, AI Chat, Voice Assistant, History, Memory, Settings */
const Views = {};

/* ---------- Animated AI core (canvas particles + rings) ---------- */
function makeCore(size = "") {
  const el = html(`<div class="core ${size}"><canvas></canvas><div class="ring r1"></div><div class="ring r2"></div><div class="ring r3"></div><div class="nucleus"></div></div>`);
  const cv = $("canvas", el), ctx = cv.getContext("2d");
  let raf, t = 0;
  function draw() {
    const w = cv.width = cv.clientWidth * (window.devicePixelRatio || 1), h = cv.height = cv.clientHeight * (window.devicePixelRatio || 1);
    ctx.clearRect(0, 0, w, h);
    const cx = w / 2, cy = h / 2, R = w * .33, st = Voice.state;
    const amp = st === "listening" ? 10 + Voice.level * 40 + Math.random() * 8 : st === "speaking" ? 14 + Math.sin(t * .4) * 10 : st === "thinking" ? 6 : 2.5;
    const color = st === "listening" ? "38,227,154" : "0,229,255";
    ctx.beginPath();
    for (let i = 0; i <= 120; i++) {
      const a = i / 120 * Math.PI * 2, r = R + Math.sin(a * 6 + t * .08) * amp * .6 + Math.sin(a * 11 - t * .05) * amp * .4;
      const x = cx + Math.cos(a) * r, y = cy + Math.sin(a) * r; i ? ctx.lineTo(x, y) : ctx.moveTo(x, y);
    }
    ctx.strokeStyle = `rgba(${color},.7)`; ctx.lineWidth = 2 * (window.devicePixelRatio || 1); ctx.shadowColor = `rgb(${color})`; ctx.shadowBlur = 12; ctx.stroke();
    for (let i = 0; i < 26; i++) {
      const a = i / 26 * Math.PI * 2 + t * .006 * (i % 2 ? 1 : -1), r = R * 1.18 + Math.sin(t * .03 + i) * 6;
      ctx.fillStyle = `rgba(${color},${.25 + (i % 3) * .2})`; ctx.beginPath(); ctx.arc(cx + Math.cos(a) * r, cy + Math.sin(a) * r, 1.6 * (window.devicePixelRatio || 1), 0, 7); ctx.fill();
    }
    t++;
    if (!document.body.classList.contains("lowpower")) raf = requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
  const sync = s => { el.classList.toggle("listening", s === "listening"); el.classList.toggle("speaking", s === "speaking"); el.classList.toggle("thinking", s === "thinking"); };
  Voice.on("state", sync);
  el._stop = () => cancelAnimationFrame(raf);
  return el;
}

/* ---------- Chat engine (shared by Chat, Voice and Home) ---------- */
const Chat = {
  cid: null,
  async send(text, { images = [], container, speak = false, mode = "chat" } = {}) {
    if (!text && !images.length) return;
    container && this.addMsg(container, { role: "user", content: text, images });
    const typing = container && this.addTyping(container);
    Voice.setState("thinking");
    try {
      const r = await API.post("/api/chat", { message: text, conversation_id: this.cid, images, mode });
      this.cid = r.conversation_id;
      typing && typing.remove();
      container && this.addMsg(container, { role: "assistant", content: r.reply, meta: r });
      Voice.setState("idle");
      if (speak || (Voice.cfg.autoSpeak && mode === "voice")) await Voice.speak(r.reply);
      if (r.pending?.length) App.refreshNotifs();
      return r;
    } catch (e) {
      typing && typing.remove();
      Voice.setState("idle");
      container && this.addMsg(container, { role: "assistant", content: "⚠️ " + e.message });
      throw e;
    }
  },
  addTyping(c) { const t = html(`<div class="msg assistant typing"><span></span><span></span><span></span></div>`); c.appendChild(t); c.scrollTop = c.scrollHeight; return t; },
  addMsg(c, { role, content, images = [], meta = {} }) {
    const m = html(`<div class="msg ${role}"><div class="md">${role === "user" ? esc(content).replace(/\n/g, "<br>") : md(content)}</div></div>`);
    images.forEach(src => m.appendChild(html(`<img src="${esc(src)}" alt="">`)));
    if (meta.tools?.length) m.appendChild(html(`<div class="tool-trace">⚙ ${meta.tools.map(t => `<span class="${t.ok === false ? "fail" : ""}">${esc(t.tool)}</span>`).join("")}</div>`));
    (meta.media || []).forEach(x => {
      if (x.type === "image") m.appendChild(html(`<a href="${esc(x.url)}" target="_blank"><img src="${esc(x.url)}" alt="generated"></a>`));
      if (x.type === "file") m.appendChild(html(`<p><a class="btn sm" href="${esc(x.url)}?dl=1">⬇ ${esc(x.name)}</a></p>`));
      if (x.type === "image_search" || x.type === "video_search") {
        m.appendChild(html(`<div class="media-grid" style="margin-top:.5em">${(x.items || []).slice(0, 6).map(i => `<a href="${esc(i.page || i.url)}" target="_blank"><img src="${esc(i.thumb)}" loading="lazy" alt=""><div class="cap ellipsis">${esc(i.title)}</div></a>`).join("")}</div>`));
      }
    });
    if (meta.sources?.length) m.appendChild(html(`<div class="sources">${meta.sources.filter(s => s.url).map(s => `<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title || s.url)}</a>`).join("")}</div>`));
    (meta.pending || []).forEach(p => m.appendChild(pendingCard(p)));
    if (role === "assistant") {
      const bar = html(`<div class="meta"><button class="btn sm" data-s>🔊</button><button class="btn sm" data-c>কপি</button>${meta.provider ? `<span>${esc(meta.provider)}${meta.ms ? " · " + (meta.ms / 1000).toFixed(1) + "s" : ""}</span>` : ""}</div>`);
      $("[data-s]", bar).onclick = () => Voice.state === "speaking" ? Voice.stopSpeaking() : Voice.speak(content);
      $("[data-c]", bar).onclick = () => copyText(content);
      m.appendChild(bar);
    }
    c.appendChild(m); c.scrollTop = c.scrollHeight;
    return m;
  },
};

function pendingCard(p) {
  const el = html(`<div class="pending-card"><b>⚠ অনুমোদন প্রয়োজন</b><p class="small">${esc(p.summary)}</p>
    <div class="row"><button class="btn sm ok" data-y>অনুমোদন</button><button class="btn sm danger" data-n>বাতিল</button></div></div>`);
  const decide = async (yes, btn) => act(btn, async () => {
    const r = await API.post(`/api/pending/${p.id}`, { approve: yes });
    el.innerHTML = r.status === "done" ? `✅ সম্পন্ন: <span class="small">${esc(JSON.stringify(r.result).slice(0, 200))}</span>` :
      r.status === "rejected" ? "❌ বাতিল করা হয়েছে" : `⚠ ব্যর্থ: ${esc(r.error)}`;
    App.refreshNotifs();
  });
  $("[data-y]", el).onclick = e => decide(true, e.target);
  $("[data-n]", el).onclick = e => decide(false, e.target);
  return el;
}

function chatPanel({ mode = "chat", placeholder = "JARVIS-কে কিছু বলুন বা জিজ্ঞেস করুন…" } = {}) {
  const el = html(`<div class="chat-wrap">
    <div class="messages"></div>
    <div class="attach-preview"></div>
    <div class="composer glass">
      <label class="icon-btn" title="ছবি যোগ করুন" style="margin:0">📎<input type="file" accept="image/*" multiple hidden></label>
      <textarea rows="1" placeholder="${esc(placeholder)}"></textarea>
      <button class="icon-btn" data-send title="Send">➤</button>
      <button class="mic-btn" data-mic title="Voice">🎙</button>
    </div></div>`);
  const box = $(".messages", el), ta = $("textarea", el), prev = $(".attach-preview", el), mic = $("[data-mic]", el);
  let images = [];
  $("input[type=file]", el).onchange = async e => {
    for (const f of e.target.files) images.push(await fileToDataURL(f));
    prev.innerHTML = images.map(s => `<img src="${s}">`).join("");
  };
  ta.oninput = () => { ta.style.height = "auto"; ta.style.height = Math.min(160, ta.scrollHeight) + "px"; };
  const send = async (speak = false) => {
    const text = ta.value.trim(); if (!text && !images.length) return;
    ta.value = ""; ta.oninput(); const imgs = images; images = []; prev.innerHTML = "";
    try { await Chat.send(text, { images: imgs, container: box, speak, mode }); } catch {}
  };
  ta.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } };
  $("[data-send]", el).onclick = () => send();
  mic.onclick = async () => {
    if (Voice.state === "listening") return Voice.stopListening();
    mic.classList.add("live");
    try {
      const text = await Voice.listen(t => ta.value = t);
      mic.classList.remove("live");
      if (text) { ta.value = text; await send(true); }
      if (Voice.cfg.continuous && text) setTimeout(() => mic.click(), 400);
    } catch (e) { mic.classList.remove("live"); toast(e.message, "error"); }
  };
  el.box = box; el.textarea = ta;
  return el;
}

async function loadConversation(box, cid) {
  Chat.cid = cid; box.innerHTML = loading();
  const r = await API.get(`/api/conversations/${cid}`);
  box.innerHTML = "";
  r.messages.forEach(m => Chat.addMsg(box, { role: m.role, content: m.content, meta: m.meta || {} }));
}

/* ======================= HOME ======================= */
Views.home = {
  title: "Home", icon: "◉",
  async render(v) {
    const prof = App.settings?.profile || {};
    v.innerHTML = "";
    const top = html(`<div class="glass hud-top">
      <div class="hud-side">
        <div class="hud-stat"><div class="k">TIME</div><div class="v clock" id="hClock">--:--</div></div>
        <div class="hud-stat"><div class="k">DATE</div><div class="v" id="hDate"></div></div>
        <div class="hud-stat"><div class="k">WEATHER</div><div class="v" id="hWeather">…</div></div>
      </div>
      <div class="core-wrap"><div id="coreSlot"></div><div class="core-label" id="coreLabel">ট্যাপ করে কথা বলুন</div></div>
      <div class="hud-side">
        <div class="hud-stat"><div class="k">AI SYSTEM</div><div class="v" id="hAI">…</div></div>
        <div class="hud-stat"><div class="k">BATTERY</div><div class="v" id="hBat">…</div></div>
        <div class="hud-stat"><div class="k">NETWORK</div><div class="v" id="hNet">…</div></div>
      </div></div>`);
    v.appendChild(top);
    const core = makeCore(); $("#coreSlot", top).appendChild(core);
    const label = $("#coreLabel", top);
    Voice.on("state", s => { if (label.isConnected) label.textContent = { idle: "ট্যাপ করে কথা বলুন", listening: "শুনছি…", thinking: "চিন্তা করছি…", speaking: "বলছি… (থামাতে ট্যাপ)" }[s]; });

    const greet = html(`<div class="card glass" style="margin-top:.9em"><h2 id="greet"></h2><div id="homeReply" class="md muted">আমি eLu JaRViS. বলুন, আজ কীভাবে সাহায্য করতে পারি?</div>
      <div class="composer" style="padding:0;margin-top:.7em"><textarea rows="1" placeholder="দ্রুত প্রশ্ন বা কমান্ড…"></textarea><button class="btn primary" data-go>➤</button></div></div>`);
    v.appendChild(greet);
    const h = new Date().getHours();
    $("#greet", greet).textContent = `${h < 5 ? "শুভ রাত্রি" : h < 12 ? "শুভ সকাল" : h < 17 ? "শুভ অপরাহ্ন" : h < 20 ? "শুভ সন্ধ্যা" : "শুভ রাত্রি"}, ${prof.call_me || prof.name || "Sir"}`;
    const replyBox = $("#homeReply", greet), ta = $("textarea", greet);
    const ask = async (text, speak) => {
      if (!text) return; replyBox.innerHTML = loading("চিন্তা করছি…");
      try { const r = await Chat.send(text, { speak, mode: speak ? "voice" : "chat" }); replyBox.innerHTML = md(r.reply); r.pending?.forEach(p => replyBox.appendChild(pendingCard(p))); (r.media || []).filter(m => m.type === "image").forEach(m => replyBox.appendChild(html(`<img class="result-img" src="${esc(m.url)}">`))); }
      catch (e) { replyBox.textContent = e.message; }
    };
    $("[data-go]", greet).onclick = () => { ask(ta.value.trim()); ta.value = ""; };
    ta.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("[data-go]", greet).click(); } };
    core.onclick = async () => {
      if (Voice.state === "speaking") return Voice.stopSpeaking();
      if (Voice.state === "listening") return Voice.stopListening();
      try { const t = await Voice.listen(x => replyBox.textContent = x); if (t) ask(t, true); } catch (e) { toast(e.message, "error"); }
    };

    const quick = html(`<div class="card glass" style="margin-top:.9em"><h3>দ্রুত কাজ</h3><div class="quick"></div></div>`);
    const Q = [
      ["🎙", "ভয়েস", () => App.go("voice")], ["💬", "চ্যাট", () => App.go("chat")], ["🔍", "সার্চ", () => App.go("search")],
      ["📷", "ক্যামেরা", () => App.go("camera")], ["✅", "কাজ", () => App.go("personal")], ["⏰", "রিমাইন্ডার", () => App.go("personal", "reminders")],
      ["📰", "খবর", () => App.go("search", "news")], ["🌦", "আবহাওয়া", () => ask("আজকের আবহাওয়া কেমন?")], ["📊", "রিপোর্ট", () => ask("আজকের দৈনিক রিপোর্ট দাও")],
      ["🔦", "টর্চ", () => ask("টর্চ জ্বালাও")], ["🎨", "ছবি তৈরি", () => App.go("image")], ["💻", "কোডিং", () => App.go("coding")],
    ];
    Q.forEach(([ic, l, fn]) => { const b = html(`<button class="btn"><span class="ic">${ic}</span>${l}</button>`); b.onclick = fn; $(".quick", quick).appendChild(b); });
    v.appendChild(quick);

    const lower = html(`<div class="grid c2" style="margin-top:.9em">
      <div class="card glass"><div class="row between"><h3>আজকের কাজ</h3><button class="btn sm" data-go="personal">সব</button></div><div class="list" id="hTasks">${loading()}</div></div>
      <div class="card glass"><div class="row between"><h3>সাম্প্রতিক কথোপকথন</h3><button class="btn sm" data-go="history">সব</button></div><div class="list" id="hConv">${loading()}</div></div></div>`);
    $$("[data-go]", lower).forEach(b => b.onclick = () => App.go(b.dataset.go));
    v.appendChild(lower);

    const tick = () => { const c = $("#hClock"); if (!c) return clearInterval(App._clock); const d = new Date(); c.textContent = d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", second: "2-digit" }); $("#hDate").textContent = d.toLocaleDateString("bn-BD", { weekday: "long", day: "numeric", month: "long" }); };
    clearInterval(App._clock); App._clock = setInterval(tick, 1000); tick();

    API.get("/api/status?full=1").then(r => {
      const s = r.status, b = s.battery || {};
      $("#hAI").textContent = s.ai.active ? `${s.ai.active} ✓` : "অফলাইন মোড";
      $("#hBat").textContent = b.percentage != null ? `${b.percentage}% ${b.status === "CHARGING" ? "⚡" : ""}` : "N/A";
      $("#hNet").textContent = s.online ? (s.wifi?.ssid && !s.wifi.error ? `Wi-Fi: ${s.wifi.ssid.replace(/"/g, "")}` : "অনলাইন") : "অফলাইন";
    }).catch(() => {});
    API.get("/api/weather").then(r => { const w = r.weather; $("#hWeather").textContent = `${Math.round(w.temp)}°C ${w.desc}`; }).catch(() => { const e = $("#hWeather"); if (e) e.textContent = "N/A"; });
    API.get("/api/tasks?status=todo").then(r => {
      $("#hTasks").innerHTML = r.items.slice(0, 6).map(t => `<div class="item"><span class="chip ${t.priority == 1 ? "danger" : ""}">P${t.priority}</span><div class="grow ellipsis">${esc(t.title)}</div></div>`).join("") || `<div class="empty">কোনো বাকি কাজ নেই 🎉</div>`;
    }).catch(() => {});
    API.get("/api/conversations").then(r => {
      const el = $("#hConv");
      el.innerHTML = r.items.slice(0, 6).map(c => `<div class="item" data-cid="${c.id}" style="cursor:pointer"><div class="grow ellipsis">${esc(c.title)}</div><span class="small muted">${fmtTime(c.updated_at)}</span></div>`).join("") || `<div class="empty">এখনও কোনো কথোপকথন নেই</div>`;
      $$("[data-cid]", el).forEach(i => i.onclick = () => { Chat.cid = +i.dataset.cid; App.go("chat"); });
    }).catch(() => {});
  },
};

/* ======================= AI CHAT ======================= */
Views.chat = {
  title: "AI Chat", icon: "💬", chatMode: true,
  async render(v) {
    v.innerHTML = "";
    const head = html(`<div class="row between" style="margin-bottom:.4em"><span class="muted small">ইন্টারনেট সার্চ, মেমোরি, রিমাইন্ডার, ডিভাইস কন্ট্রোল সব এখান থেকেই</span>
      <div class="row"><button class="btn sm" data-sum>সারসংক্ষেপ</button><button class="btn sm" data-new>+ নতুন</button></div></div>`);
    const panel = chatPanel();
    v.append(head, panel);
    $("[data-new]", head).onclick = () => { Chat.cid = null; panel.box.innerHTML = ""; welcome(); };
    $("[data-sum]", head).onclick = e => act(e.target, async () => {
      if (!Chat.cid) return toast("আগে কিছু কথা বলুন");
      const r = await API.post(`/api/conversations/${Chat.cid}/summary`);
      modal(resultBox(r.summary, { title: "কথোপকথনের সারসংক্ষেপ" }));
    });
    const welcome = () => Chat.addMsg(panel.box, { role: "assistant", content: "হ্যালো! আমি **eLu JaRViS**। প্রশ্ন করুন, ছবি পাঠান, বা কমান্ড দিন - যেমন:\n- আজকের খবর কী?\n- কাল সকাল ৮টায় অফিসের কথা মনে করিয়ে দিও\n- YouTube খোলো\n- ১৫% of ২৫০০" });
    if (Chat.cid) await loadConversation(panel.box, Chat.cid).catch(e => toast(e.message, "error")); else welcome();
    panel.textarea.focus();
  },
};

/* ======================= VOICE ASSISTANT ======================= */
Views.voice = {
  title: "Voice Assistant", icon: "🎙",
  render(v) {
    v.innerHTML = "";
    const wrap = html(`<div class="grid">
      <div class="card glass" style="text-align:center"><div id="vCore"></div><div class="core-label" id="vLabel">কোর-এ ট্যাপ করে কথা বলুন</div>
        <p id="vEngineInfo" class="small muted">ইঞ্জিনের সক্ষমতা যাচাই হচ্ছে…</p>
        <p id="vHeard" class="muted" style="min-height:1.5em"></p>
        <div class="row" style="justify-content:center">
          <button class="btn" id="vStop">⏹ থামাও</button>
          <label class="row" style="margin:0"><input type="checkbox" id="vCont"> একটানা কথোপকথন</label>
          <label class="row" style="margin:0"><input type="checkbox" id="vWake"> "Jarvis" ওয়েক ওয়ার্ড</label>
          <select id="vLang" style="width:auto"><option value="bn-BD">বাংলা</option><option value="en-US">English</option><option value="ar-SA">العربية</option><option value="hi-IN">हिन्दी</option></select>
        </div></div>
      <div class="card glass"><h3>কথোপকথন</h3><div class="messages" id="vMsgs" style="max-height:45vh"></div></div></div>`);
    v.appendChild(wrap);
    const core = makeCore(); $("#vCore", wrap).appendChild(core);
    const heard = $("#vHeard", wrap), msgs = $("#vMsgs", wrap), label = $("#vLabel", wrap);
    const engineInfo = $("#vEngineInfo", wrap);
    Voice.on("state", s => { if (label.isConnected) label.textContent = ({ idle: Voice.status().wakeListening ? "জার্ভিস শব্দ শুনছি…" : "কোর-এ ট্যাপ করে কথা বলুন", listening: "শুনছি…", wake_word_detected: "ওয়েক ওয়ার্ড শনাক্ত হয়েছে", speech_detected: "কথা শনাক্ত হয়েছে", recording: "রেকর্ড করছি…", transcribing: "কথা লিখে নিচ্ছি…", processing: "প্রসেস করছি…", thinking: "চিন্তা করছি…", generating_response: "উত্তর তৈরি করছি…", speaking: "বলছি… (থামাতে ট্যাপ করুন)", interrupted: "কথা থামানো হয়েছে", paused: "বিরতি", fallback: "বিকল্প ইঞ্জিন ব্যবহার করছি", error: "ভয়েসে সমস্যা হয়েছে" })[s] || s; });
    Voice.on("status", st => {
      if (engineInfo?.isConnected) engineInfo.textContent = st.wakeUnavailableReason ? st.wakeUnavailableReason :
        `${st.wakeListening ? "🎙 Wake listening · " : ""}STT: ${st.engine.stt} · TTS: ${st.engine.tts} · ${st.engine.processing} · Mode: ${st.mode}`;
      if (label.isConnected && Voice.state === "idle") label.textContent = st.wakeListening ? "জার্ভিস শব্দ শুনছি…" : "কোর-এ ট্যাপ করে কথা বলুন";
    });
    if (engineInfo) {
      const st = Voice.status();
      engineInfo.textContent = st.wakeUnavailableReason || `${st.wakeListening ? "🎙 Wake listening · " : ""}STT: ${st.engine.stt} · TTS: ${st.engine.tts} · Mode: ${st.mode}`;
    }
    if (Voice.status().wakeListening) label.textContent = "জার্ভিস শব্দ শুনছি…";
    $("#vCont", wrap).checked = Voice.cfg.continuous; $("#vWake", wrap).checked = Voice.cfg.wake; $("#vLang", wrap).value = Voice.cfg.lang;
    $("#vCont", wrap).onchange = e => Voice.save({ continuous: e.target.checked });
    $("#vLang", wrap).onchange = e => Voice.save({ lang: e.target.value });
    $("#vWake", wrap).onchange = e => {
      Voice.save({ wake: e.target.checked });
      if (e.target.checked) {
        const started = Voice.startWake(cmd => handle(cmd));
        const why = Voice.status().wakeUnavailableReason;
        if (started) toast("'Jarvis' বললেই শুনব (অ্যাপ স্ক্রিনে খোলা থাকলে)");
        else toast(why || "Wake phrase এখন চালু করা যায়নি", "error");
      } else Voice.stopWake();
    };
    $("#vStop", wrap).onclick = () => { Voice.stopSpeaking(); Voice.stopListening(); Voice.save({ continuous: false }); $("#vCont", wrap).checked = false; };
    const handle = async cmd => {
      let text = cmd;
      if (!text) { try { text = await Voice.listen(t => heard.textContent = t); } catch (e) { return toast(e.message, "error"); } }
      heard.textContent = text || "(কিছু শোনা যায়নি)";
      if (!text) { if (!/[\u0980-\u09FF]/.test("")) Voice.speak(Voice.cfg.lang.startsWith("bn") ? "দুঃখিত, বুঝতে পারিনি। আবার বলুন।" : "Sorry, I didn't catch that."); return; }
      const lc = text.toLowerCase();
      if (/^(stop|থামো|চুপ|বন্ধ করো)$/.test(lc)) return Voice.stopSpeaking();
      if (/(text mode|টেক্সট মোড|চ্যাট মোড)/.test(lc)) return App.go("chat");
      const nav = Object.entries(Views).find(([k, vw]) => lc.includes(vw.title.toLowerCase()) && /(open|খোলো|যাও)/.test(lc));
      if (nav) return App.go(nav[0]);
      try { await Chat.send(text, { container: msgs, mode: "voice" }); } catch {}
      if (Voice.cfg.continuous && $("#vCont")) setTimeout(() => handle(), 500);
    };
    core.onclick = () => { if (Voice.state === "speaking") return Voice.stopSpeaking(); if (Voice.state === "listening") return Voice.stopListening(); handle(); };
    if (Voice.cfg.wake) Voice.startWake(cmd => handle(cmd));
  },
};

/* ======================= HISTORY ======================= */
Views.history = {
  title: "History", icon: "🕘",
  async render(v) {
    v.innerHTML = `<div class="card glass"><div class="row"><input class="grow" id="hq" placeholder="পুরোনো কথোপকথনে খুঁজুন…"></div><div class="list" id="hl" style="margin-top:.6em">${loading()}</div></div>`;
    const load = async q => {
      const r = await API.get("/api/conversations" + (q ? `?q=${encodeURIComponent(q)}` : ""));
      $("#hl").innerHTML = r.items.map(c => `<div class="item"><div class="grow" style="cursor:pointer" data-open="${c.id}"><div class="ellipsis">${esc(c.title)}</div><div class="small muted">${fmtTime(c.updated_at)} · ${c.mode} ${c.count ? "· " + c.count + " বার্তা" : ""}</div></div><button class="btn sm danger" data-del="${c.id}">✕</button></div>`).join("") || `<div class="empty">কিছু পাওয়া যায়নি</div>`;
      $$("[data-open]").forEach(e => e.onclick = () => { Chat.cid = +e.dataset.open; App.go("chat"); });
      $$("[data-del]").forEach(e => e.onclick = async () => { if (await confirmBox("এই কথোপকথন মুছে ফেলবেন?")) { await API.del(`/api/conversations/${e.dataset.del}`); if (Chat.cid == e.dataset.del) Chat.cid = null; load($("#hq").value); } });
    };
    $("#hq").oninput = debounce(e => load(e.target.value));
    load().catch(e => toast(e.message, "error"));
  },
};

/* ======================= MEMORY ======================= */
Views.memory = {
  title: "Memory", icon: "🧠",
  async render(v) {
    v.innerHTML = `<div class="grid">
      <div class="card glass"><h3>নতুন তথ্য মনে রাখুন</h3>
        <form id="mf" class="row"><input name="content" class="grow" placeholder="যেমন: আমার জন্মদিন ১২ মার্চ" required>
        <select name="kind" style="width:auto"><option value="fact">তথ্য</option><option value="preference">পছন্দ</option><option value="profile">প্রোফাইল</option><option value="note">গুরুত্বপূর্ণ</option></select>
        <button class="btn primary">সংরক্ষণ</button></form>
        <div class="row" style="margin-top:.6em"><label class="row" style="margin:0"><input type="checkbox" id="mEnabled"> মেমোরি সংরক্ষণ চালু</label>
        <button class="btn sm" id="mExport">⬇ Export JSON</button></div></div>
      <div class="card glass"><div class="row"><input id="mq" class="grow" placeholder="মেমোরি খুঁজুন…"><select id="mk" style="width:auto"><option value="">সব</option><option value="fact">তথ্য</option><option value="preference">পছন্দ</option><option value="profile">প্রোফাইল</option><option value="note">গুরুত্বপূর্ণ</option></select></div>
        <div class="list" id="ml" style="margin-top:.6em"></div></div></div>`;
    const load = async () => {
      const r = await API.get(`/api/memory?q=${encodeURIComponent($("#mq").value)}&kind=${$("#mk").value}`);
      $("#mEnabled").checked = r.enabled;
      $("#ml").innerHTML = r.items.map(m => `<div class="item"><span class="chip">${esc(m.kind)}</span><div class="grow">${esc(m.content)}<div class="small muted">${fmtTime(m.updated_at)}</div></div><button class="btn sm" data-edit="${m.id}">✎</button><button class="btn sm danger" data-del="${m.id}">✕</button></div>`).join("") || `<div class="empty">কোনো মেমোরি নেই। চ্যাটে বলুন "মনে রাখো …"</div>`;
      $$("[data-del]").forEach(b => b.onclick = async () => { await API.del(`/api/memory/${b.dataset.del}`); load(); });
      $$("[data-edit]").forEach(b => b.onclick = async () => {
        const m = r.items.find(x => x.id == b.dataset.edit);
        const f = html(`<form><h3>মেমোরি সম্পাদনা</h3><textarea name="content">${esc(m.content)}</textarea><div class="row" style="justify-content:flex-end"><button type="button" class="btn" data-close>বাতিল</button><button class="btn primary">সংরক্ষণ</button></div></form>`);
        const close = modal(f);
        f.onsubmit = async e => { e.preventDefault(); await API.put(`/api/memory/${m.id}`, formData(f)); close(); load(); };
      });
    };
    $("#mf").onsubmit = async e => { e.preventDefault(); await act(e.submitter, () => API.post("/api/memory", formData(e.target))); e.target.reset(); load(); };
    $("#mq").oninput = debounce(load); $("#mk").onchange = load;
    $("#mEnabled").onchange = e => API.post("/api/settings", { memory_enabled: e.target.checked }).then(() => toast("সংরক্ষিত", "ok"));
    $("#mExport").onclick = e => act(e.target, async () => { const r = await API.get("/api/memory/export"); location.href = r.file + "?dl=1"; });
    load().catch(e => toast(e.message, "error"));
  },
};

/* API keys section (Settings > AI Provider): one card per provider, several keys per provider (one per line) */
const AI_KEY_PROVIDERS = [
  { id: "groq", name: "Groq", desc: "Voice, “Hey Jarvis” and fast chat", url: "https://console.groq.com/keys", main: 1, free: 1 },
  { id: "gemini", name: "Google AI Studio", desc: "Gemini chat, web search and images", url: "https://aistudio.google.com/apikey", main: 1, free: 1 },
  { id: "openrouter", name: "OpenRouter", desc: "Many models, some of them free", url: "https://openrouter.ai/keys", free: 1 },
  { id: "openai", name: "OpenAI", desc: "GPT models (paid) or any OpenAI-compatible server", url: "https://platform.openai.com/api-keys" },
];

/* ======================= SETTINGS ======================= */
Views.settings = {
  title: "Settings", icon: "⚙",
  async render(v) {
    v.innerHTML = loading();
    const s = await API.get("/api/settings");
    const e = s.env, p = s.profile || {}, ui = s.ui || {};
    v.innerHTML = "";
    const tabs = html(`<div class="tabs">${["প্রোফাইল", "AI Provider", "ভয়েস", "থিম", "সার্ভিস", "নিরাপত্তা", "সিস্টেম"].map((t, i) => `<button class="btn sm ${i ? "" : "active"}" data-t="${i}">${t}</button>`).join("")}</div>`);
    v.appendChild(tabs);
    const pages = [];
    // Profile
    pages.push(html(`<form class="card glass" data-save="profile"><h3>ব্যবহারকারী প্রোফাইল</h3>
      <div class="grid c2"><label>নাম<input name="name" value="${esc(p.name || "")}"></label><label>JARVIS কী বলে ডাকবে<input name="call_me" value="${esc(p.call_me || "")}"></label>
      <label>শহর (আবহাওয়ার জন্য)<input name="city" value="${esc(p.city || "Dhaka")}"></label><label>পেশা<input name="profession" value="${esc(p.profession || "")}"></label>
      <label>পছন্দের ভাষা<input name="language" value="${esc(p.language || "বাংলা")}"></label><label>আগ্রহ<input name="interests" value="${esc(p.interests || "")}"></label></div>
      <label>JARVIS-এর কথা বলার স্টাইল<input name="assistant_style" value="${esc(s.assistant_style || "")}" placeholder="যেমন: সংক্ষিপ্ত, মজার, আনুষ্ঠানিক"></label>
      <button class="btn primary">সংরক্ষণ</button></form>`));
    // AI  (API keys section)
    const aiPage = html(`<div class="aikeys">
      <div class="kTag">FREE API KEYS</div>
      <h2 class="kTitle">Add your keys</h2>
      <p class="muted">One is enough to start. With both, JARVIS gets voice, chat and web search.</p>
      <div id="kCards"></div>
      <button type="button" class="btn sm" id="kMore"></button>
      <p class="small muted kInfo">ⓘ Got several keys? Put one per line. Free limits count per key, so JARVIS moves to the next when one runs out.</p>
      <button type="button" class="btn primary block kBig" id="kGo"></button>
      <p class="small muted kFoot">🔒 Keys are stored privately on this phone and only ever sent to the provider they belong to.</p>
      <details class="kAdv"><summary>Advanced · provider priority, models, Ollama, base URL</summary>
      <form class="card glass" data-save="env"><h3>AI Provider</h3>
      <label>প্রাধান্য<select name="AI_PROVIDER">${["auto", "gemini", "groq", "openrouter", "openai", "ollama"].map(x => `<option ${e.AI_PROVIDER === x ? "selected" : ""}>${x}</option>`).join("")}</select></label>
      <div class="grid c2">
      <label>Gemini model<input name="GEMINI_MODEL" list="mdl-gemini" placeholder="auto" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(e.GEMINI_MODEL || "")}"></label>
      <label>Groq model<input name="GROQ_MODEL" list="mdl-groq" placeholder="auto" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(e.GROQ_MODEL || "")}"></label>
      <label>OpenRouter model (free)<input name="OPENROUTER_MODEL" list="mdl-openrouter" placeholder="auto" autocomplete="off" autocapitalize="off" spellcheck="false" value="${esc(e.OPENROUTER_MODEL || "")}"></label>
      <datalist id="mdl-gemini"></datalist><datalist id="mdl-groq"></datalist><datalist id="mdl-openrouter"></datalist>
      <label>OpenAI-compatible Base URL<input name="OPENAI_BASE_URL" value="${esc(e.OPENAI_BASE_URL || "https://api.openai.com/v1")}"></label>
      <label>Ollama (অফলাইন AI) চালু? (1/0)<input name="OLLAMA_ENABLED" value="${esc(e.OLLAMA_ENABLED || "0")}"></label><label>Ollama model<input name="OLLAMA_MODEL" value="${esc(e.OLLAMA_MODEL || "qwen2.5:1.5b")}"></label></div>
      <p class="small muted">মডেলের ঘর খালি রাখলে বা <b>auto</b> লিখলে অ্যাপ নিজেই কাজ করা মডেল বেছে নেবে। কোনো মডেল বন্ধ হয়ে গেলেও অ্যাপ নিজে ঠিক করে নেয়।</p>
      <div class="row"><button type="button" class="btn sm" data-mlist="gemini">🔎 Gemini মডেল</button><button type="button" class="btn sm" data-mlist="groq">🔎 Groq মডেল</button><button type="button" class="btn sm" data-mlist="openrouter">🔎 OpenRouter ফ্রি মডেল</button></div>
      <div class="row"><button class="btn primary">সংরক্ষণ</button><button type="button" class="btn" id="testAI">AI পরীক্ষা করুন</button><span class="small muted">সক্রিয়: ${esc(s.ai.active || "কোনোটি নয়")}</span></div></form></details></div>`);
    pages.push(aiPage);
    // Voice
    const vc = Voice.cfg;
    const voicePage = html(`<div class="card glass"><h3>ভয়েস সেটিংস</h3><div class="grid c2">
      <label>Hybrid Voice Mode<select id="sMode"><option value="AUTO">Auto</option><option value="LOCAL_ONLY">Local only (verified on-device)</option><option value="PREMIUM_CLOUD">Premium cloud STT</option><option value="MANUAL_PROVIDER">Manual provider</option><option value="LOW_POWER">Low power</option><option value="DATA_SAVER">Data saver</option></select></label>
      <label>Speech-to-Text ইঞ্জিন<select id="sStt"><option value="auto">Auto (capability-aware)</option><option value="android">Android SpeechRecognizer</option><option value="browser">Browser SpeechRecognition</option><option value="cloud">Cloud Whisper (audio upload)</option></select></label>
      <label>ভাষা<select id="sLang"><option value="bn-BD">বাংলা (bn-BD)</option><option value="en-US">English (US)</option><option value="en-GB">English (UK)</option><option value="ar-SA">Arabic</option><option value="hi-IN">Hindi</option></select></label>
      <label>Text-to-Speech<select id="sTts"><option value="auto">Auto</option><option value="browser">Browser voices</option><option value="native">Android Native TTS</option></select></label>
      <label>Voice Personality<select id="sProfile"><option>Sweet Companion</option><option>Cute Friendly</option><option>Warm Natural</option><option>Calm and Relaxed</option><option>Elegant Premium</option><option>Professional Assistant</option><option>Energetic Assistant</option><option>Serious and Focused</option><option>Gentle Night Voice</option><option>Clear Instructional Voice</option></select></label>
      <label>Speaking Speed<select id="sSpeed"><option value="auto">Adaptive</option><option value="slow">Slow</option><option value="normal">Normal</option><option value="fast">Fast</option><option value="custom">Custom slider</option></select></label>
      <label>Custom Rate <input type="range" id="sRate" min=".5" max="2" step=".1"></label><label>Pitch (supported voices only) <input type="range" id="sPitch" min=".5" max="2" step=".1"></label></div>
      <label class="row"><input type="checkbox" id="sAuto"> ভয়েস মোডে উত্তর জোরে পড়ে শোনাবে</label>
      <label class="row"><input type="checkbox" id="sCloud"> Cloud-এ অডিও পাঠানোর স্পষ্ট অনুমতি (Whisper / Cloud STT)</label>
      <p class="small muted">LOCAL_ONLY মোডে নিশ্চিত on-device speech recognition না থাকলে JARVIS অডিও আপলোড বা network-backed recognition ব্যবহার করবে না। Browser/Android service-এর locality নিশ্চিত না হলে সেটিকে offline বলা হবে না।</p>
      <button class="btn" id="sTest">🔊 পরীক্ষা</button>
      <p class="small muted">বাংলা কণ্ঠের জন্য: Android Settings > Text-to-speech > Google TTS > বাংলা ভয়েস ডাউনলোড করুন।</p></div>`);
    pages.push(voicePage);
    // Theme
    pages.push(html(`<div class="card glass"><h3>থিম ও পারফরম্যান্স</h3>
      <div class="row"><button class="btn" data-theme="dark">🌙 Dark</button><button class="btn" data-theme="light">☀ Light</button></div>
      <label style="margin-top:1em">Accent রং<input type="color" id="accent" value="${esc(ui.accent || "#00e5ff")}" style="height:44px"></label>
      <label class="row"><input type="checkbox" id="lowpower" ${ui.lowpower ? "checked" : ""}> Low-power মোড (কম RAM/ব্যাটারির ফোনের জন্য অ্যানিমেশন বন্ধ)</label></div>`));
    // Services
    pages.push(html(`<form class="card glass" data-save="env"><h3>অন্যান্য সার্ভিস (ঐচ্ছিক)</h3><div class="grid c2">
      <label>EMAIL_ADDRESS<input name="EMAIL_ADDRESS" value="${esc(e.EMAIL_ADDRESS)}"></label><label>EMAIL_APP_PASSWORD (Gmail App Password)<input name="EMAIL_APP_PASSWORD" value="${esc(e.EMAIL_APP_PASSWORD)}" autocomplete="off"></label>
      <label>SMTP host<input name="EMAIL_SMTP_HOST" value="${esc(e.EMAIL_SMTP_HOST || "smtp.gmail.com")}"></label><label>IMAP host<input name="EMAIL_IMAP_HOST" value="${esc(e.EMAIL_IMAP_HOST || "imap.gmail.com")}"></label>
      <label>HOME_ASSISTANT_URL<input name="HOME_ASSISTANT_URL" value="${esc(e.HOME_ASSISTANT_URL)}" placeholder="http://192.168.0.10:8123"></label><label>HOME_ASSISTANT_TOKEN<input name="HOME_ASSISTANT_TOKEN" value="${esc(e.HOME_ASSISTANT_TOKEN)}" autocomplete="off"></label>
      <label>VIRUSTOTAL_API_KEY (FREE)<input name="VIRUSTOTAL_API_KEY" value="${esc(e.VIRUSTOTAL_API_KEY)}" autocomplete="off"></label><label>DEFAULT_CITY<input name="DEFAULT_CITY" value="${esc(e.DEFAULT_CITY || "Dhaka")}"></label></div>
      <button class="btn primary">সংরক্ষণ</button></form>`));
    // Security
    pages.push(html(`<div class="card glass"><h3>পিন পরিবর্তন</h3><form id="pwf" class="grid c2"><input name="old" type="password" placeholder="পুরোনো পিন" required><input name="new" type="password" placeholder="নতুন পিন" minlength="4" required><button class="btn primary">পরিবর্তন</button></form>
      <h3 style="margin-top:1em">ডেটা নিয়ন্ত্রণ</h3><div class="row"><button class="btn" id="backup">⬇ সম্পূর্ণ ব্যাকআপ</button><button class="btn" onclick="App.go('security')">নিরাপত্তা টুলস</button><button class="btn danger" id="logout">লগআউট</button></div></div>`));
    // System
    pages.push(html(`<div class="card glass"><h3>সিস্টেম</h3><p class="small">ভার্সন ${esc(s.version)} · Android Native API: ${s.native_android ? "✅" : "❌"} · File root: <code>${esc(s.files_root)}</code></p>
      <div class="grid c2" style="margin:12px 0">
      <button class="btn" id="permRuntime" type="button">🔐 Runtime permissions</button>
      <button class="btn" id="permStorage" type="button">📁 All files access</button>
      <button class="btn" id="permWrite" type="button">☀ Modify system settings</button>
      <button class="btn" id="permBattery" type="button">🔋 Battery optimization</button>
      <button class="btn" id="permApp" type="button">⚙ App permissions</button>
    </div>
    <label class="row"><input type="checkbox" id="autoStartBoot"> ফোন রিস্টার্ট হলে eLu JaRViS নিজে থেকে চালু হবে</label>
    <p class="small muted">Auto-start ঐচ্ছিক। Android/OEM background policy এটি আটকে দিতে পারে; এমন হলে অ্যাপ একবার খুলুন।</p>
    <button class="btn" id="diag">🩺 ডায়াগনস্টিক চালান</button><div id="diagOut"></div></div>`));
    pages.forEach((pg, i) => { if (i) pg.classList.add("hidden"); v.appendChild(pg); });
    $$("[data-t]", tabs).forEach(b => b.onclick = () => { $$("[data-t]", tabs).forEach(x => x.classList.remove("active")); b.classList.add("active"); pages.forEach((pg, i) => pg.classList.toggle("hidden", i != b.dataset.t)); });

    $$("form[data-save]", v).forEach(f => f.onsubmit = async ev => {
      ev.preventDefault(); const d = formData(f);
      await act(ev.submitter, async () => {
        if (f.dataset.save === "profile") { const style = d.assistant_style; delete d.assistant_style; await API.post("/api/settings", { profile: d, assistant_style: style }); App.settings.profile = d; }
        else await API.post("/api/settings", { env: d });
        toast("সংরক্ষিত হয়েছে", "ok"); App.refreshStatus();
      });
    });
    const MODEL_FIELD = { gemini: "GEMINI_MODEL", groq: "GROQ_MODEL", openrouter: "OPENROUTER_MODEL" };
    $("#testAI", v).onclick = ev => act(ev.target, async () => {
      toast("প্রতিটি AI provider পরীক্ষা হচ্ছে…");
      const r = await API.post("/api/settings/test-ai");
      (r.results || []).forEach(x => {   // show the model that really works (it may have been replaced automatically)
        const inp = x.ok && MODEL_FIELD[x.provider] ? $(`input[name="${MODEL_FIELD[x.provider]}"]`, v) : null;
        if (inp && x.model && x.model !== "auto") inp.value = x.model;
      });
      const rows = (r.results || []).map(x => x.ok ? `✅ ${x.provider} · ${x.model} · ${x.ms}ms` : `❌ ${x.provider}: ${x.error}`);
      modal(`<h3>AI পরীক্ষার ফল (${r.working}/${r.total} চালু)</h3><div class="small aiRes">${rows.map(esc).join("<br><br>")}</div><div class="row" style="justify-content:flex-end;margin-top:1em"><button class="btn primary" data-close>OK</button></div>`);
      App.refreshStatus();
    });
    $$("[data-mlist]", v).forEach(b => b.onclick = () => act(b, async () => {
      const pid = b.dataset.mlist;
      const r = await API.post("/api/settings/models", { provider: pid });
      const dl = $(`#mdl-${pid}`, v); if (dl) dl.innerHTML = (r.models || []).map(m => `<option value="${esc(m)}"></option>`).join("");
      const inp = $(`input[name="${MODEL_FIELD[pid]}"]`, v);
      if (inp && r.recommended) inp.value = r.recommended;
      toast(`${(r.models || []).length}টি মডেল পাওয়া গেছে · সুপারিশ: ${r.recommended || "—"} · সংরক্ষণ চাপুন`, "ok", 6000);
    }));
    // ---- API keys section ----
    {
      let K = s.keys || {}, preferred = e.AI_PROVIDER || "auto", more = false;
      const cards = $("#kCards", v), goBtn = $("#kGo", v), moreBtn = $("#kMore", v);
      const stChip = st => st === "ok" ? `<span class="chip ok">✓ ok</span>` : st === "limit" ? `<span class="chip warn">limit reached</span>`
        : st === "bad" ? `<span class="chip danger">invalid</span>` : `<span class="chip">unverified</span>`;
      const total = () => Object.values(K).reduce((n, x) => n + (x.count || 0), 0);
      const typedIds = () => $$(".kin", cards).filter(t => t.value.trim()).map(t => t.dataset.kin);
      const cardHTML = p => {
        const info = K[p.id] || { count: 0, keys: [] };
        return `<div class="card glass kcard"><div class="row between"><b class="kName">${esc(p.name)}</b>
          ${info.count ? `<span class="chip ok">✓ ${info.count} key${info.count > 1 ? "s" : ""}</span>` : `<span class="chip">○ Not added</span>`}</div>
          <div class="small muted">${esc(p.desc)}</div>
          ${info.keys.map((k, i) => `<div class="krow"><span class="mono grow">${esc(k.mask)}</span>${stChip(k.state)}<button type="button" class="btn sm" data-kdel="${p.id}|${i}" aria-label="Delete key">✕</button></div>`).join("")}
          <textarea class="code kin" data-kin="${p.id}" rows="2" spellcheck="false" autocapitalize="off" autocomplete="off" placeholder="${info.count ? "Add more keys (one per line)" : "Paste your key"}" aria-label="${esc(p.name)} API key"></textarea>
          <div class="row">${info.count ? `<button type="button" class="btn sm" data-ktest="${p.id}">🔌 Test</button>` : ""}${info.count && preferred !== p.id ? `<button type="button" class="btn sm" data-kuse="${p.id}">⭐ Use for chat</button>` : ""}${info.count > 1 ? `<button type="button" class="btn sm danger" data-kclear="${p.id}">Clear all</button>` : ""}${info.count && preferred === p.id ? `<span class="chip ok">Active AI</span>` : ""}</div>
          <a class="klink" href="${p.url}" target="_blank" rel="noopener">Get a ${p.free ? "free " : ""}key ↗</a></div>`;
      };
      const updateGo = () => {
        const typed = typedIds().length;
        goBtn.disabled = !typed && !total();
        goBtn.textContent = typed ? "Save keys" : total() ? "Continue →" : "Add a key to continue";
      };
      const draw = () => {
        const keep = Object.fromEntries($$(".kin", cards).map(t => [t.dataset.kin, t.value]));
        cards.innerHTML = AI_KEY_PROVIDERS.filter(p => p.main || more).map(cardHTML).join("");
        $$(".kin", cards).forEach(t => { t.value = keep[t.dataset.kin] || ""; });
        moreBtn.textContent = more ? "− Fewer providers" : "+ More providers (OpenRouter, OpenAI)";
        updateGo();
      };
      const sync = r => { if (r.keys) K = r.keys; App.refreshStatus(); };
      const showMsgs = (title, msgs) => { if (msgs.length) modal(`<h3>${esc(title)}</h3><p class="small" style="white-space:pre-wrap">${esc(msgs.join("\n"))}</p><div class="row" style="justify-content:flex-end"><button class="btn primary" data-close>OK</button></div>`); };
      const addKeys = async pid => {
        const ta = $(`.kin[data-kin="${pid}"]`, cards);
        const r = await API.post("/api/settings/keys", { action: "add", provider: pid, keys: ta.value });
        ta.value = ""; sync(r); return r;
      };
      cards.oninput = updateGo;
      moreBtn.onclick = () => { more = !more; draw(); };
      cards.onclick = ev => {
        const b = ev.target.closest("button"); if (!b) return;
        if (b.dataset.ktest) return act(b, async () => {
          toast("Checking keys…");
          const r = await API.post("/api/settings/keys/test", { provider: b.dataset.ktest }); sync(r); draw();
          toast(`${K[b.dataset.ktest].name}: ${r.working}/${r.total} keys working`, r.working ? "ok" : "error");
        });
        if (b.dataset.kdel) return act(b, async () => {
          const [pid, i] = b.dataset.kdel.split("|");
          if (!(await confirmBox("এই key মুছবেন?", "মুছুন"))) return;
          sync(await API.post("/api/settings/keys", { action: "delete", provider: pid, index: +i })); draw(); toast("Key মুছে গেছে", "ok");
        });
        if (b.dataset.kclear) return act(b, async () => {
          const pid = b.dataset.kclear;
          if (!(await confirmBox(`${K[pid].name}-এর সব key মুছবেন?`, "মুছুন"))) return;
          sync(await API.post("/api/settings/keys", { action: "clear", provider: pid })); draw(); toast("সব key মুছে গেছে", "ok");
        });
        if (b.dataset.kuse) return act(b, async () => {
          const pid = b.dataset.kuse;
          await API.post("/api/settings", { env: { AI_PROVIDER: pid } });
          preferred = pid; const sel = $("select[name=AI_PROVIDER]", v); if (sel) sel.value = pid;
          App.refreshStatus(); draw(); toast(`${K[pid].name} এখন প্রথম পছন্দের AI`, "ok");
        });
      };
      goBtn.onclick = () => {
        const ids = typedIds();
        if (!ids.length) return App.go("home");
        act(goBtn, async () => {
          toast("Checking keys…");
          let added = 0; const msgs = [];
          for (const pid of ids) { const r = await addKeys(pid); added += r.added; msgs.push(...r.messages); }
          draw();
          toast(added ? `✅ ${added} key${added > 1 ? "s" : ""} added` : "No key added", added ? "ok" : "error");
          showMsgs(added ? "Some notes" : "No key added", msgs);
        }).then(updateGo);
      };
      draw();
    }
    // voice bindings
    const sv = $("#sVoice", v);
    const fillVoices = () => { sv.innerHTML = `<option value="">স্বয়ংক্রিয়</option>` + Voice.voices().map(x => `<option ${x.name === vc.voice ? "selected" : ""} value="${esc(x.name)}">${esc(x.name)} (${x.lang})</option>`).join(""); };
    fillVoices(); Voice.on("voices", fillVoices);
    $("#sMode", v).value = vc.mode; $("#sStt", v).value = vc.stt; $("#sLang", v).value = vc.lang; $("#sTts", v).value = vc.tts;
    $("#sProfile", v).value = vc.profile; $("#sSpeed", v).value = vc.speedMode; $("#sRate", v).value = vc.rate; $("#sPitch", v).value = vc.pitch;
    $("#sAuto", v).checked = vc.autoSpeak; $("#sCloud", v).checked = vc.allowCloudAudio;
    $("#sMode", v).onchange = x => Voice.save({ mode: x.target.value });
    $("#sStt", v).onchange = x => Voice.save({ stt: x.target.value }); $("#sLang", v).onchange = x => Voice.save({ lang: x.target.value });
    $("#sTts", v).onchange = x => Voice.save({ tts: x.target.value }); sv.onchange = x => Voice.save({ voice: x.target.value });
    $("#sProfile", v).onchange = x => Voice.save({ profile: x.target.value }); $("#sSpeed", v).onchange = x => Voice.save({ speedMode: x.target.value });
    $("#sRate", v).oninput = x => Voice.save({ rate: +x.target.value }); $("#sPitch", v).oninput = x => Voice.save({ pitch: +x.target.value });
    $("#sAuto", v).onchange = x => Voice.save({ autoSpeak: x.target.checked });
    $("#sCloud", v).onchange = x => Voice.save({ allowCloudAudio: x.target.checked });
    $("#sTest", v).onclick = () => Voice.speak(Voice.cfg.lang.startsWith("bn") ? "আমি ই-লু জার্ভিস। আপনার সেবায় প্রস্তুত।" : "eLu JaRViS online and at your service.");
    // theme
    $$("[data-theme]", v).forEach(b => b.onclick = () => App.applyUI({ theme: b.dataset.theme }, true));
    $("#accent", v).oninput = x => App.applyUI({ accent: x.target.value }, true);
    $("#lowpower", v).onchange = x => App.applyUI({ lowpower: x.target.checked }, true);
    $("#pwf", v).onsubmit = async ev => { ev.preventDefault(); await act(ev.submitter, async () => { await API.post("/api/auth/password", formData(ev.target)); toast("পিন পরিবর্তন হয়েছে", "ok"); ev.target.reset(); }); };
    $("#backup", v).onclick = ev => act(ev.target, async () => { const r = await API.post("/api/security/backup"); location.href = r.file + "?dl=1"; });
    $("#logout", v).onclick = async () => { await API.post("/api/auth/logout"); location.reload(); };
    // Android permission/special-access controls: available only inside the native APK.
    const nativeBridge = window.JarvisAndroid;
    const safeNativeCall = (fn, label) => {
      if (!nativeBridge || typeof nativeBridge[fn] !== "function") { toast("এই অপশনটি Android APK-তে ব্যবহারযোগ্য", "warning"); return; }
      try { nativeBridge[fn](); } catch (err) { toast(`${label}: ${err.message || err}`, "error"); }
    };
    $("#permRuntime", v).onclick = () => safeNativeCall("requestFeaturePermissions", "Runtime permissions");
    $("#permStorage", v).onclick = () => safeNativeCall("requestStorageAccess", "All files access");
    $("#permWrite", v).onclick = () => safeNativeCall("requestWriteSettings", "Modify system settings");
    $("#permBattery", v).onclick = () => safeNativeCall("requestBatteryOptimizationExemption", "Battery optimization");
    $("#permApp", v).onclick = () => safeNativeCall("openAppSettings", "App permissions");
    $("#diag", v).onclick = ev => act(ev.target, async () => {
      const r = await API.get("/api/diagnostics");
      $("#diagOut").innerHTML = `<h4>${r.issues.length ? "⚠ সমস্যা" : "✅ সব ঠিক আছে"}</h4><ul>${r.issues.map(i => `<li>${esc(i)}</li>`).join("")}</ul><pre>${esc(JSON.stringify(r.status, null, 2))}</pre>`;
    });
  },
};
