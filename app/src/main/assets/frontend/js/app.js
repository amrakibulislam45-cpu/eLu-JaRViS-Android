/* eLu JaRViS - App shell: auth, router, navigation, status, notifications, theme, PWA */
const NAV = [
  ["home", "Home"], ["chat", "AI Chat"], ["voice", "Voice Assistant"], ["search", "Internet Search"],
  ["personal", "Personal Assistant"], ["coding", "Coding Assistant"], ["camera", "Camera & Vision"],
  ["image", "Image Generator"], ["video", "Video Tools"], ["files", "File Manager"], ["research", "Research Assistant"],
  ["education", "Education"], ["smarthome", "Smart Home"], ["automation", "Automation"], ["data", "Data Analysis"],
  ["comms", "Communication"], ["security", "Security"], ["creative", "Creative Studio"],
  ["history", "History"], ["memory", "Memory"], ["settings", "Settings"],
];

const App = {
  settings: { profile: {} }, current: null, onLeave: null, _poll: null,

  async boot() {
    let savedUI = {};
    try { savedUI = JSON.parse(localStorage.getItem("jarvis_ui") || "{}"); } catch {}
    this.applyUI(savedUI);
    this.bindShell();
    let h;
    try { h = await API.get("/api/health"); }
    catch (e) { $("#boot .boot-text span").textContent = e.message; return; }
    $("#sideFoot").textContent = `${h.app} v${h.version}`;
    $("#boot").classList.add("hidden");
    if (h.setup_needed) return this.showAuth(true);
    if (!h.logged_in) return this.showAuth(false);
    this.start();
  },

  showAuth(setup = false) {
    $("#app").classList.add("hidden"); $("#auth").classList.remove("hidden");
    $("#setupFields").classList.toggle("hidden", !setup);
    $("#authSubtitle").textContent = setup ? "প্রথমবার সেটআপ: নিজের ইউজারনেম ও পিন/পাসওয়ার্ড ঠিক করুন (পাসওয়ার্ড কমপক্ষে ৪ অক্ষর)" : "Your Personal Intelligent AI Assistant";
    $("#authBtn").textContent = setup ? "সেটআপ সম্পন্ন করুন" : "প্রবেশ করুন";
    const f = $("#authForm");
    f.password.autocomplete = setup ? "new-password" : "current-password";
    $("#confirmField").classList.toggle("hidden", !setup);
    f.confirm.required = setup;
    f.username.value = ""; f.password.value = ""; f.confirm.value = "";
    f.onsubmit = async e => {
      e.preventDefault(); $("#authError").textContent = "";
      const data = formData(f);
      data.username = (data.username || "").trim();
      if (setup) {
        if (data.username.length < 3) { $("#authError").textContent = "ইউজারনেম কমপক্ষে ৩ অক্ষরের হতে হবে।"; return; }
        if (data.password !== data.confirm) { $("#authError").textContent = "দুইবার লেখা পিন/পাসওয়ার্ড মিলছে না।"; return; }
      }
      delete data.confirm;
      await act($("#authBtn"), async () => {
        try { await API.post(setup ? "/api/auth/setup" : "/api/auth/login", data); f.password.value = ""; f.confirm.value = ""; this.start(); }
        catch (er) { $("#authError").textContent = er.message; }
      });
    };
    setTimeout(() => (setup ? f.username : f.username.value ? f.password : f.username).focus(), 100);
  },

  async start() {
    $("#auth").classList.add("hidden"); $("#app").classList.remove("hidden");
    try {
      const s = await API.get("/api/settings");
      this.settings = s;
      if (s.ui && Object.keys(s.ui).length) this.applyUI(s.ui);
    } catch {}
    await Voice.loadSettings();
    this.renderNav();
    window.onhashchange = () => this.route();
    this.route();
    this.refreshStatus();
    this.refreshNotifs();
    clearInterval(this._poll);
    this._poll = setInterval(() => { if (!document.hidden) { this.refreshStatus(); this.refreshNotifs(true); } }, 30000);
    if (Voice.cfg.wake) Voice.startWake(cmd => this.wakeCommand(cmd));
  },

  renderNav() {
    $("#nav").innerHTML = NAV.map(([k, l]) => `<a href="#/${k}" data-v="${k}"><span class="ic">${Views[k]?.icon || "•"}</span>${l}</a>`).join("");
    $$("#nav a").forEach(a => a.onclick = () => this.closeMenu());
  },

  go(view, sub) { location.hash = `#/${view}${sub ? "/" + sub : ""}`; },

  route() {
    const [, view = "home", sub] = location.hash.replace(/^#/, "").split("/");
    const V = Views[view] || Views.home;
    if (this.onLeave) { try { this.onLeave(); } catch {} this.onLeave = null; }
    this.current = view;
    $("#viewTitle").textContent = V.title;
    $$("#nav a").forEach(a => a.classList.toggle("active", a.dataset.v === view));
    const el = $("#view");
    el.className = "view" + (V.chatMode ? " chat-view" : "");
    el.innerHTML = "";
    el.scrollTop = 0;
    Promise.resolve(V.render(el, sub)).catch(e => { el.innerHTML = `<div class="card glass">⚠ ${esc(e.message)}</div>`; });
  },

  bindShell() {
    $("#menuBtn").onclick = () => { $("#sidebar").classList.add("open"); $("#scrim").classList.add("show"); };
    $("#scrim").onclick = () => this.closeMenu();
    $("#bellBtn").onclick = () => $("#notifPanel").classList.contains("hidden") ? this.openNotifs() : $("#notifPanel").classList.add("hidden");
    $("#notifClear").onclick = async () => { await API.del("/api/notifications"); this.refreshNotifs(); };
    document.addEventListener("click", e => {
      const p = $("#notifPanel");
      if (!p.classList.contains("hidden") && !p.contains(e.target) && !$("#bellBtn").contains(e.target)) p.classList.add("hidden");
    });
    window.addEventListener("online", () => this.refreshStatus());
    window.addEventListener("offline", () => { $("#pillNet").className = "pill off"; toast("ইন্টারনেট সংযোগ নেই - অফলাইন ফিচারগুলো চলবে", "error"); });
  },
  closeMenu() { $("#sidebar").classList.remove("open"); $("#scrim").classList.remove("show"); },

  async refreshStatus() {
    try {
      const s = (await API.get("/api/status?full=0")).status;
      $("#pillNet").className = "pill " + (s.online ? "on" : "off"); $("#pillNet").textContent = s.online ? "● Online" : "● Offline";
      $("#pillAI").className = "pill " + (s.ai.active ? "on" : "off"); $("#pillAI").textContent = s.ai.active ? "AI: " + s.ai.active : "AI: offline";
      const b = s.battery || {};
      $("#pillBat").textContent = b.percentage != null ? `🔋${b.percentage}%` : "🔋--";
      $("#pillBat").className = "pill " + (b.percentage != null && b.percentage < 20 ? "off" : "");
      this.setBadge(s.unread + s.pending);
    } catch {}
  },

  setBadge(n) { const b = $("#bellBadge"); b.textContent = n; b.classList.toggle("hidden", !n); },

  async refreshNotifs(silent) {
    try {
      const [n, p] = await Promise.all([API.get("/api/notifications"), API.get("/api/pending")]);
      $("#pendingList").innerHTML = "";
      p.items.forEach(x => $("#pendingList").appendChild(pendingCard(x)));
      $("#notifList").innerHTML = n.items.map(x => `<div class="notif ${esc(x.level)} ${x.seen ? "" : "unread"}"><b>${esc(x.title)}</b><div class="small">${esc(x.body)}</div><div class="small muted">${fmtTime(x.created_at)}</div></div>`).join("") || (p.items.length ? "" : `<div class="empty">কোনো নোটিফিকেশন নেই</div>`);
      const unread = n.items.filter(x => !x.seen);
      this.setBadge(unread.length + p.items.length);
      // Surface new alerts (reminders etc.) inside the app and speak them
      const lastSeen = +localStorage.getItem("jarvis_last_notif") || 0;
      const fresh = unread.filter(x => x.id > lastSeen);
      if (fresh.length) {
        localStorage.setItem("jarvis_last_notif", Math.max(...fresh.map(x => x.id)));
        if (silent && lastSeen) fresh.slice(0, 3).forEach(x => { toast(`🔔 ${x.title}: ${x.body}`, x.level === "danger" ? "error" : "info", 8000); });
      }
    } catch {}
  },
  openNotifs() { $("#notifPanel").classList.remove("hidden"); API.post("/api/notifications/seen").then(() => this.setBadge($$("#pendingList .pending-card").length)).catch(() => {}); },

  applyUI(ui, save = false) {
    const cur = Object.assign(JSON.parse(localStorage.getItem("jarvis_ui") || "{}"), ui);
    document.body.classList.toggle("light", cur.theme === "light");
    document.body.classList.toggle("lowpower", !!cur.lowpower);
    if (cur.accent) { document.documentElement.style.setProperty("--accent", cur.accent); document.documentElement.style.setProperty("--accent-glow", cur.accent + "59"); }
    else { document.documentElement.style.removeProperty("--accent"); document.documentElement.style.removeProperty("--accent-glow"); }
    $('meta[name="theme-color"]').content = cur.theme === "light" ? "#eef5fb" : "#02060f";
    localStorage.setItem("jarvis_ui", JSON.stringify(cur));
    if (save) API.post("/api/settings", { ui: cur }).catch(() => {});
  },

  async wakeCommand(cmd) {
    if (this.current !== "voice") this.go("voice");
    toast("🎙 Jarvis সক্রিয়");
    if (!cmd) { try { cmd = await Voice.listen(); } catch (e) { return toast(e.message, "error"); } }
    if (cmd) Chat.send(cmd, { mode: "voice", container: $("#vMsgs") || null, speak: true }).catch(() => {});
  },
};

/* PWA: service worker (offline app shell, "Add to Home screen") */
if ("serviceWorker" in navigator) window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));

document.addEventListener("DOMContentLoaded", () => App.boot());
