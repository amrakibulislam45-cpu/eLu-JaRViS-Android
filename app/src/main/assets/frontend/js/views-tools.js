/* eLu JaRViS - Tool views: Search, Research, Personal Assistant, Coding, Camera & Vision, Image Generator, Video Tools */

/* Tab helper: defs = [[key, label, renderFn(el)]] */
function tabbed(v, defs, sub) {
  v.innerHTML = "";
  const bar = html(`<div class="tabs">${defs.map(([k, l]) => `<button class="btn sm" data-k="${k}">${l}</button>`).join("")}</div>`);
  const body = html(`<div></div>`);
  v.append(bar, body);
  const open = k => {
    const d = defs.find(x => x[0] === k) || defs[0];
    $$("[data-k]", bar).forEach(b => b.classList.toggle("active", b.dataset.k === d[0]));
    body.innerHTML = "";
    Promise.resolve(d[2](body)).catch(e => { body.innerHTML = `<div class="card glass">⚠ ${esc(e.message)}</div>`; });
  };
  $$("[data-k]", bar).forEach(b => b.onclick = () => open(b.dataset.k));
  open(sub || defs[0][0]);
}
const dl = url => { location.href = url + (url.includes("?") ? "&" : "?") + "dl=1"; };

/* ======================= INTERNET SEARCH ======================= */
Views.search = {
  title: "Internet Search", icon: "🔍",
  render(v, sub) {
    v.innerHTML = "";
    const bar = html(`<form class="card glass"><div class="row"><input name="q" class="grow" placeholder="যেকোনো কিছু খুঁজুন… (বা URL দিন)" required><button class="btn primary">খুঁজুন</button><button type="button" class="mic-btn" data-mic>🎙</button></div>
      <div class="tabs" style="margin:.7em 0 0">${[["answer", "AI উত্তর"], ["web", "ওয়েব"], ["news", "খবর"], ["images", "ছবি"], ["videos", "ভিডিও"], ["wiki", "উইকিপিডিয়া"], ["read", "পেজ পড়ুন"]].map(([k, l]) => `<button type="button" class="btn sm" data-k="${k}">${l}</button>`).join("")}</div></form>`);
    const out = html(`<div style="margin-top:.9em"></div>`);
    v.append(bar, out);
    let kind = sub || "answer";
    const setKind = k => { kind = k; $$("[data-k]", bar).forEach(b => b.classList.toggle("active", b.dataset.k === k)); };
    setKind(kind);
    $$("[data-k]", bar).forEach(b => b.onclick = () => { setKind(b.dataset.k); if (bar.q.value.trim() || kind === "news") run(); });
    const run = async () => {
      const q = bar.q.value.trim();
      out.innerHTML = loading("ইন্টারনেট থেকে তথ্য আনছি…");
      try {
        if (kind === "answer") {
          const r = await API.post("/api/search/answer", { q });
          out.innerHTML = ""; out.appendChild(resultBox(r.answer, { title: "AI উত্তর (উৎসসহ)" }));
          out.appendChild(html(`<div class="card glass list" style="margin-top:.7em">${r.sources.map((s, i) => `<div class="item"><b>[${i + 1}]</b><div class="grow"><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a><div class="small muted">${esc(s.source || "")}</div></div></div>`).join("")}</div>`));
        } else if (kind === "read") {
          const r = await API.post("/api/web/read", { url: q, summarize: true });
          out.innerHTML = ""; out.appendChild(resultBox(r.summary, { title: r.page.title || r.page.url }));
          const ask = html(`<form class="card glass row" style="margin-top:.7em"><input name="question" class="grow" placeholder="এই পেজ সম্পর্কে প্রশ্ন করুন…" required><button class="btn">জিজ্ঞেস</button></form>`);
          const ans = html(`<div></div>`);
          ask.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const a = await API.post("/api/web/read", { url: q, question: ask.question.value }); ans.innerHTML = ""; ans.appendChild(resultBox(a.answer, { title: "উত্তর" })); }); };
          out.append(ask, ans);
        } else {
          const r = await API.get(`/api/search?type=${kind}&q=${encodeURIComponent(q)}`);
          const R = r.results;
          if (!R.length) { out.innerHTML = `<div class="empty card glass">কিছু পাওয়া যায়নি</div>`; return; }
          if (kind === "images") out.innerHTML = `<div class="media-grid">${R.map(i => `<a href="${esc(i.page || i.url)}" target="_blank" rel="noopener"><img src="${esc(i.thumb)}" loading="lazy" alt=""><div class="cap ellipsis">${esc(i.title)}</div></a>`).join("")}</div>`;
          else if (kind === "videos") out.innerHTML = `<div class="media-grid">${R.map(i => `<a href="${esc(i.url)}" target="_blank" rel="noopener"><img src="${esc(i.thumb)}" loading="lazy" alt=""><div class="cap"><div class="ellipsis">${esc(i.title)}</div><span class="muted">${esc(i.channel || "")} ${esc(i.duration || "")}</span></div></a>`).join("")}</div>`;
          else out.innerHTML = `<div class="card glass list">${R.map(i => `<div class="item"><div class="grow"><a href="${esc(i.url)}" target="_blank" rel="noopener"><b>${esc(i.title)}</b></a><div class="small">${esc(i.snippet || i.extract || "")}</div><div class="small muted">${esc(i.source || "")} ${i.published ? "· " + esc(i.published) : ""}</div></div><button class="btn sm" data-read="${esc(i.url)}">সারাংশ</button></div>`).join("")}</div>`;
          $$("[data-read]", out).forEach(b => b.onclick = () => act(b, async () => { const a = await API.post("/api/web/read", { url: b.dataset.read, summarize: true }); modal(resultBox(a.summary, { title: a.page.title })); }));
        }
      } catch (e) { out.innerHTML = `<div class="card glass">⚠ ${esc(e.message)}</div>`; }
    };
    bar.onsubmit = e => { e.preventDefault(); run(); };
    $("[data-mic]", bar).onclick = async e => { try { const t = await Voice.listen(x => bar.q.value = x); if (t) { bar.q.value = t; run(); } } catch (er) { toast(er.message, "error"); } };
    if (kind === "news") run();
  },
};

/* ======================= RESEARCH ======================= */
Views.research = {
  title: "Research Assistant", icon: "🔬",
  render(v, sub) {
    tabbed(v, [
      ["topic", "বিষয় গবেষণা", el => {
        const f = html(`<form class="card glass"><h3>গভীর গবেষণা (একাধিক ওয়েবসাইট পড়ে রিপোর্ট)</h3>
          <input name="topic" placeholder="যেমন: বাংলাদেশে সৌরবিদ্যুতের ভবিষ্যৎ" required>
          <div class="row" style="margin-top:.6em"><label class="row" style="margin:0">উৎস সংখ্যা <select name="depth" style="width:auto"><option>3</option><option selected>4</option><option>6</option><option>8</option></select></label>
          <label class="row" style="margin:0">ফরম্যাট <select name="format" style="width:auto"><option value="md">Markdown</option><option value="pdf">PDF</option></select></label>
          <button class="btn primary">গবেষণা শুরু</button></div><p class="small muted">১-৩ মিনিট লাগতে পারে। AI key প্রয়োজন।</p></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => { e.preventDefault(); out.innerHTML = loading("ওয়েবসাইট পড়ছি ও বিশ্লেষণ করছি…"); try { const r = await API.post("/api/research", formData(f), { timeout: 400000 }); out.innerHTML = ""; out.appendChild(resultBox(r.report, { title: r.topic, file: r.file })); } catch (er) { out.innerHTML = `⚠ ${esc(er.message)}`; } };
        el.append(f, out);
      }],
      ["doc", "ডকুমেন্ট বিশ্লেষণ", el => {
        const f = html(`<form class="card glass"><h3>PDF / Word / Excel / PowerPoint / CSV / TXT</h3><input type="file" name="file" required accept=".pdf,.docx,.xlsx,.xlsm,.pptx,.csv,.txt,.md,.json">
          <input name="question" placeholder="প্রশ্ন (খালি রাখলে সারসংক্ষেপ দেবে)" style="margin-top:.6em">
          <label class="row">স্টাইল <select name="style" style="width:auto"><option value="bullet">বুলেট পয়েন্ট</option><option value="short">সংক্ষিপ্ত</option><option value="detailed">বিস্তারিত</option></select></label>
          <button class="btn primary">বিশ্লেষণ</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => {
          e.preventDefault(); const d = new FormData(f); if (!d.get("question")) d.append("summarize", "1");
          out.innerHTML = loading("ডকুমেন্ট পড়ছি…");
          try { const r = (await API.req("POST", "/api/documents/analyze", d)).doc; out.innerHTML = ""; out.appendChild(resultBox(r.answer || r.summary || r.text.slice(0, 3000), { title: `${r.name} (${esc(r.type)}, ${fmtBytes(r.size)})` })); out.appendChild(html(`<details class="card glass" style="margin-top:.6em"><summary>মূল লেখা দেখুন</summary><pre>${esc(r.text.slice(0, 20000))}</pre></details>`)); }
          catch (er) { out.innerHTML = `⚠ ${esc(er.message)}`; }
        };
        el.append(f, out);
      }],
      ["create", "ডকুমেন্ট তৈরি", el => {
        const f = html(`<form class="card glass"><h3>AI দিয়ে ডকুমেন্ট/রিপোর্ট তৈরি</h3><div class="grid c2"><input name="title" placeholder="শিরোনাম" required>
          <select name="type"><option value="pdf">PDF</option><option value="docx">Word (DOCX)</option><option value="xlsx">Excel (XLSX)</option><option value="pptx">PowerPoint (PPTX)</option><option value="md">Markdown</option><option value="txt">Text</option></select></div>
          <textarea name="ai_prompt" placeholder="AI কে বলুন কী লিখবে (যেমন: ছোট ব্যবসার মাসিক রিপোর্ট টেমপ্লেট)"></textarea>
          <textarea name="content" placeholder="অথবা নিজের লেখা এখানে দিন (AI prompt খালি রাখুন)"></textarea><button class="btn primary">তৈরি করুন</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const d = formData(f); if (!d.ai_prompt) delete d.ai_prompt; const r = await API.post("/api/documents/create", d); out.innerHTML = `<div class="card glass">✅ তৈরি হয়েছে: <a class="btn sm" href="${esc(r.download)}?dl=1">⬇ ${esc(r.file)}</a> <a class="btn sm" href="${esc(r.download)}" target="_blank">খুলুন</a></div>`; }); };
        el.append(f, out);
      }],
      ["files", "তৈরি করা ফাইল", async el => {
        const r = await API.get("/api/generated");
        el.innerHTML = `<div class="card glass list">${r.items.map(i => `<div class="item"><div class="grow ellipsis">${esc(i.name)}<div class="small muted">${fmtBytes(i.size)} · ${fmtTime(i.modified)}</div></div><a class="btn sm" href="${esc(i.url)}" target="_blank">খুলুন</a><a class="btn sm" href="${esc(i.url)}?dl=1">⬇</a></div>`).join("") || `<div class="empty">এখনও কোনো ফাইল তৈরি হয়নি</div>`}</div>`;
      }],
    ], sub);
  },
};

/* ======================= PERSONAL ASSISTANT ======================= */
Views.personal = {
  title: "Personal Assistant", icon: "🗓",
  render(v, sub) {
    tabbed(v, [
      ["tasks", "কাজ", el => taskList(el, "task")],
      ["routine", "রুটিন", el => taskList(el, "routine")],
      ["reminders", "রিমাইন্ডার", reminders],
      ["notes", "নোট", notes],
      ["events", "ক্যালেন্ডার", events],
      ["alarm", "অ্যালার্ম", el => {
        const f = html(`<form class="card glass"><h3>ফোনের Clock অ্যাপে অ্যালার্ম সেট (Android Native)</h3><div class="row"><input type="time" name="t" required style="width:auto"><input name="label" placeholder="লেবেল" class="grow"><button class="btn primary">সেট</button></div>
          <p class="small muted">অ্যাপ বন্ধ থাকলেও বাজবে, কারণ এটি Android-এর নিজস্ব অ্যালার্ম।</p></form>`);
        f.onsubmit = async e => { e.preventDefault(); const [h, m] = f.t.value.split(":"); await act(e.submitter, async () => { const r = await API.post("/api/alarm", { hour: +h, minute: +m, label: f.label.value || "eLu JaRViS" }); toast(r.message, "ok"); }); };
        el.appendChild(f);
      }],
      ["report", "রিপোর্ট ও পরিকল্পনা", el => {
        const c = html(`<div class="grid c2"><div class="card glass"><div class="row between"><h3>রিপোর্ট</h3><select id="rd" style="width:auto"><option value="1">দৈনিক</option><option value="7">সাপ্তাহিক</option><option value="30">মাসিক</option></select></div><div id="rOut">${loading()}</div></div>
          <form class="card glass"><h3>AI দিয়ে দিনের পরিকল্পনা</h3><textarea name="goal" placeholder="আজকের লক্ষ্য/সময় (যেমন: সকাল ৯টা-৫টা অফিস, সন্ধ্যায় পড়াশোনা)"></textarea><button class="btn primary">পরিকল্পনা তৈরি</button><div id="pOut"></div></form></div>`);
        const load = async () => { const r = (await API.get(`/api/report?days=${$("#rd", c).value}`)).report; $("#rOut", c).innerHTML = ""; $("#rOut", c).appendChild(html(`<div><div class="grid c3"><div class="hud-stat"><div class="k">সম্পন্ন</div><div class="v">${r.done}</div></div><div class="hud-stat"><div class="k">বাকি</div><div class="v">${r.pending}</div></div><div class="hud-stat"><div class="k">মেয়াদোত্তীর্ণ</div><div class="v">${r.overdue}</div></div></div><pre>${esc(r.text)}</pre><button class="btn sm" data-sp>🔊 শুনুন</button></div>`)); $("[data-sp]", c).onclick = () => Voice.speak(r.text); };
        $("#rd", c).onchange = load; load();
        $("form", c).onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/tasks/plan", formData(e.target)); $("#pOut", c).innerHTML = ""; $("#pOut", c).appendChild(resultBox(r.plan, { title: "পরিকল্পনা" })); }); };
        el.appendChild(c);
      }],
    ], sub);

    async function taskList(el, category) {
      const f = html(`<form class="card glass"><div class="grid c4"><input name="title" placeholder="${category === "routine" ? "দৈনিক রুটিন (যেমন: ব্যায়াম)" : "নতুন কাজ"}" required style="grid-column:span 2">
        <select name="priority"><option value="1">উচ্চ</option><option value="2" selected>সাধারণ</option><option value="3">নিম্ন</option></select>
        ${category === "task" ? `<input name="due" placeholder="ডেডলাইন: কাল ৫টায়">` : `<span></span>`}</div><button class="btn primary">যোগ করুন</button></form>`);
      const list = html(`<div class="card glass list" style="margin-top:.8em"></div>`);
      el.append(f, list);
      const load = async () => {
        const r = await API.get(`/api/tasks?category=${category}`);
        list.innerHTML = r.items.map(t => `<div class="item"><input type="checkbox" data-done="${t.id}" ${t.status === "done" ? "checked" : ""} style="width:auto">
          <div class="grow ${t.status === "done" ? "muted" : ""}" style="${t.status === "done" ? "text-decoration:line-through" : ""}">${esc(t.title)}<div class="small muted">${t.due_at ? "⏰ " + fmtTime(t.due_at) : ""} ${t.due_at && t.due_at < Date.now() / 1000 && t.status !== "done" ? '<span class="chip danger">মেয়াদোত্তীর্ণ</span>' : ""}</div></div>
          <span class="chip ${t.priority == 1 ? "danger" : t.priority == 3 ? "" : "ok"}">${["", "উচ্চ", "সাধারণ", "নিম্ন"][t.priority]}</span><button class="btn sm danger" data-del="${t.id}">✕</button></div>`).join("") || `<div class="empty">কিছু নেই</div>`;
        $$("[data-done]", list).forEach(c => c.onchange = async () => { await API.patch(`/api/tasks/${c.dataset.done}`, { status: c.checked ? "done" : "todo" }); load(); });
        $$("[data-del]", list).forEach(b => b.onclick = async () => { await API.del(`/api/tasks/${b.dataset.del}`); load(); });
      };
      f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, () => API.post("/api/tasks", { ...formData(f), category })); f.reset(); load(); };
      load();
    }

    async function reminders(el) {
      const f = html(`<form class="card glass"><h3>নতুন রিমাইন্ডার</h3><div class="grid c2"><input name="title" placeholder="কী মনে করাবো? (যেমন: ওষুধ খাওয়া)" required>
        <input name="when" placeholder="কখন? যেমন: আজ রাত ১০টায় / 30 মিনিট পরে / কাল সকাল ৮টা" required>
        <select name="repeat"><option value="none">একবার</option><option value="daily">প্রতিদিন</option><option value="weekly">প্রতি সপ্তাহে</option><option value="monthly">প্রতি মাসে</option><option value="hourly">প্রতি ঘন্টায়</option></select>
        <select name="kind"><option value="reminder">সাধারণ</option><option value="medicine">ওষুধ</option><option value="prayer">নামাজ</option><option value="meeting">মিটিং</option><option value="bill">বিল</option><option value="birthday">জন্মদিন</option></select></div>
        <div class="row"><button class="btn primary">সেট করুন</button><span class="small muted" id="whenHint"></span></div></form>`);
      const list = html(`<div class="card glass list" style="margin-top:.8em"></div>`);
      el.append(f, list);
      f.when.oninput = debounce(async () => { try { const r = await API.post("/api/parse-time", { text: f.when.value }); $("#whenHint", f).textContent = r.human ? "→ " + r.human : "সময় বোঝা যায়নি"; } catch {} }, 400);
      const load = async () => {
        const r = await API.get("/api/reminders");
        list.innerHTML = r.items.map(x => `<div class="item"><span class="chip">${esc(x.kind)}</span><div class="grow">${esc(x.title)}<div class="small muted">⏰ ${fmtTime(x.remind_at)} ${x.repeat !== "none" ? "· 🔁 " + esc(x.repeat) : ""}</div></div>
          <input type="checkbox" data-act="${x.id}" ${x.active ? "checked" : ""} style="width:auto" title="চালু/বন্ধ"><button class="btn sm danger" data-del="${x.id}">✕</button></div>`).join("") || `<div class="empty">কোনো রিমাইন্ডার নেই</div>`;
        $$("[data-act]", list).forEach(c => c.onchange = () => API.patch(`/api/reminders/${c.dataset.act}`, { active: c.checked }));
        $$("[data-del]", list).forEach(b => b.onclick = async () => { await API.del(`/api/reminders/${b.dataset.del}`); load(); });
      };
      f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { await API.post("/api/reminders", formData(f)); toast("রিমাইন্ডার সেট হয়েছে", "ok"); f.reset(); load(); }); };
      load();
      el.appendChild(html(`<p class="small muted">রিমাইন্ডার অ্যাপের embedded engine চালু থাকলে নোটিফিকেশন + ভয়েসে জানাবে। Android ব্যাটারি অপ্টিমাইজেশন বা Force Stop-এর কারণে background task সীমিত হতে পারে।</p>`));
    }

    async function notes(el) {
      const f = html(`<form class="card glass"><input name="title" placeholder="শিরোনাম"><textarea name="body" placeholder="নোট লিখুন…" required></textarea>
        <div class="row"><input name="tags" placeholder="ট্যাগ (কমা দিয়ে)" class="grow"><label class="row" style="margin:0"><input type="checkbox" name="encrypted" style="width:auto"> 🔒 এনক্রিপ্ট</label><button class="btn primary">সংরক্ষণ</button></div></form>`);
      const search = html(`<input placeholder="নোট খুঁজুন…" style="margin-top:.8em">`);
      const list = html(`<div class="grid c2" style="margin-top:.8em"></div>`);
      el.append(f, search, list);
      const load = async () => {
        const r = await API.get(`/api/notes?q=${encodeURIComponent(search.value)}`);
        list.innerHTML = r.items.map(n => `<div class="card glass"><div class="row between"><b>${n.encrypted ? "🔒 " : ""}${esc(n.title || "নোট")}</b><button class="btn sm danger" data-del="${n.id}">✕</button></div><div class="md">${md(n.body)}</div><div class="small muted">${esc(n.tags)} · ${fmtTime(n.updated_at)}</div></div>`).join("") || `<div class="empty">কোনো নোট নেই</div>`;
        $$("[data-del]", list).forEach(b => b.onclick = async () => { if (await confirmBox("নোটটি মুছবেন?")) { await API.del(`/api/notes/${b.dataset.del}`); load(); } });
      };
      search.oninput = debounce(load);
      f.onsubmit = async e => { e.preventDefault(); const d = formData(f); d.encrypted = f.encrypted.checked; await act(e.submitter, () => API.post("/api/notes", d)); f.reset(); load(); };
      load();
    }

    async function events(el) {
      const f = html(`<form class="card glass"><div class="grid c2"><input name="title" placeholder="ইভেন্টের নাম" required><input name="when" placeholder="কখন? যেমন: ১৫ ডিসেম্বর বিকাল ৪টা" required>
        <input name="duration" type="number" value="60" placeholder="মিনিট"><input name="location" placeholder="স্থান"></div><div class="row"><button class="btn primary">যোগ</button><button type="button" class="btn" data-ics>⬇ ICS (Google Calendar-এ ইমপোর্ট)</button></div></form>`);
      const list = html(`<div class="card glass list" style="margin-top:.8em"></div>`);
      el.append(f, list);
      const load = async () => {
        const r = await API.get("/api/events");
        list.innerHTML = r.items.map(x => `<div class="item"><div class="grow">${esc(x.title)}<div class="small muted">📅 ${fmtTime(x.start_at)} ${x.location ? "· 📍 " + esc(x.location) : ""}</div></div><button class="btn sm danger" data-del="${x.id}">✕</button></div>`).join("") || `<div class="empty">কোনো ইভেন্ট নেই</div>`;
        $$("[data-del]", list).forEach(b => b.onclick = async () => { await API.del(`/api/events/${b.dataset.del}`); load(); });
      };
      f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, () => API.post("/api/events", formData(f))); f.reset(); load(); };
      $("[data-ics]", f).onclick = e => act(e.target, async () => dl((await API.get("/api/events/ics")).file));
      load();
    }
  },
};

/* ======================= CODING ASSISTANT ======================= */
Views.coding = {
  title: "Coding Assistant", icon: "💻",
  render(v, sub) {
    const LANGS = ["python", "javascript", "bash", "c", "cpp", "java"];
    tabbed(v, [
      ["editor", "এডিটর ও রান", async el => {
        const c = html(`<div class="grid">
          <div class="card glass"><div class="row"><select id="lang" style="width:auto">${LANGS.map(l => `<option>${l}</option>`).join("")}</select>
            <select id="action" style="width:auto"><option value="generate">কোড তৈরি</option><option value="explain">ব্যাখ্যা</option><option value="debug">Debug</option><option value="optimize">Optimize</option><option value="test">Test লিখুন</option><option value="document">ডকুমেন্টেশন</option><option value="review">Code Review</option><option value="add_feature">ফিচার যোগ</option><option value="sql">SQL</option><option value="architecture">আর্কিটেকচার</option></select>
            <span class="small muted" id="rt"></span></div>
            <input id="task" placeholder="কী করতে চান? (যেমন: ফাইবোনাচি সিরিজ প্রিন্ট করো)" style="margin-top:.6em">
            <textarea id="code" class="code" rows="14" spellcheck="false" placeholder="# এখানে কোড লিখুন বা পেস্ট করুন"></textarea>
            <textarea id="stdin" rows="2" placeholder="stdin ইনপুট (ঐচ্ছিক)"></textarea>
            <div class="row"><button class="btn primary" id="ask">🤖 AI সাহায্য</button><button class="btn ok" id="run">▶ রান</button><button class="btn" id="fix">🔧 অটো-ফিক্স (রান→ঠিক→আবার রান)</button><button class="btn sm" id="cp">কপি</button></div></div>
          <div id="out"></div></div>`);
        el.appendChild(c);
        const out = $("#out", c), code = $("#code", c), lang = $("#lang", c);
        code.onkeydown = e => { if (e.key === "Tab") { e.preventDefault(); const s = code.selectionStart; code.setRangeText("    ", s, code.selectionEnd, "end"); } };
        API.get("/api/code/runtimes").then(r => $("#rt", c).textContent = "Runtime: " + Object.entries(r.runtimes).map(([k, ok]) => `${k}${ok ? "✓" : "✗"}`).join(" ")).catch(() => {});
        const showRun = r => html(`<div class="card glass"><div class="row between"><h3>${r.exit_code === 0 && !r.timed_out ? "✅ সফল" : "❌ ত্রুটি"}</h3><span class="small muted">exit ${r.exit_code ?? "-"} · ${r.time_ms}ms ${r.timed_out ? "· timeout" : ""}</span></div>
          ${r.compile_output ? `<h4>Compile</h4><pre>${esc(r.compile_output)}</pre>` : ""}<h4>Output</h4><pre>${esc(r.stdout || "(কোনো output নেই)")}</pre>${r.stderr ? `<h4>Error</h4><pre class="err">${esc(r.stderr)}</pre>` : ""}</div>`);
        $("#run", c).onclick = e => act(e.target, async () => { const r = await API.post("/api/code/run", { code: code.value, language: lang.value, stdin: $("#stdin", c).value }); out.innerHTML = ""; out.appendChild(showRun(r.result)); });
        $("#ask", c).onclick = e => act(e.target, async () => {
          const r = await API.post("/api/code/assist", { task: $("#task", c).value, code: code.value, language: lang.value, action: $("#action", c).value });
          out.innerHTML = ""; const box = resultBox(r.result, { title: "AI উত্তর" }); out.appendChild(box);
          if (r.blocks?.length) { const b = html(`<button class="btn primary">⬆ কোডটি এডিটরে বসান</button>`); b.onclick = () => { const blk = r.blocks[r.blocks.length - 1]; code.value = blk.code; if (LANGS.includes(blk.language)) lang.value = blk.language; }; box.appendChild(b); }
        });
        $("#fix", c).onclick = e => act(e.target, async () => {
          const r = await API.post("/api/code/fix", { code: code.value, language: lang.value, stdin: $("#stdin", c).value });
          code.value = r.code; out.innerHTML = `<div class="card glass"><h3>${r.success ? "✅ কোড ঠিকমতো চলছে" : "⚠ ৩ বার চেষ্টার পরও ঠিক হয়নি"}</h3><p class="small">${r.attempts.length} বার রান করা হয়েছে।</p></div>`;
          out.appendChild(showRun(r.attempts[r.attempts.length - 1].result));
        });
        $("#cp", c).onclick = () => copyText(code.value);
      }],
      ["projects", "প্রজেক্ট বিল্ডার", async el => {
        const f = html(`<form class="card glass"><h3>আইডিয়া থেকে সম্পূর্ণ প্রজেক্ট (একাধিক ফাইল)</h3><input name="name" placeholder="প্রজেক্টের নাম (ইংরেজি)"><textarea name="idea" placeholder="যেমন: একটি Python CLI টু-ডু অ্যাপ, JSON ফাইলে সেভ হবে, টেস্টসহ" required></textarea><button class="btn primary">তৈরি করুন</button></form>`);
        const list = html(`<div class="card glass list" style="margin-top:.8em"></div>`), view = html(`<div style="margin-top:.8em"></div>`);
        el.append(f, list, view);
        const load = async () => {
          const r = await API.get("/api/code/projects");
          list.innerHTML = r.items.map(p => `<div class="item"><div class="grow">📁 ${esc(p.name)}<div class="small muted">${p.count} ফাইল</div></div><button class="btn sm" data-open="${esc(p.name)}">খুলুন</button><button class="btn sm" data-test="${esc(p.name)}">🧪 টেস্ট</button><button class="btn sm" data-zip="${esc(p.name)}">⬇ ZIP</button></div>`).join("") || `<div class="empty">কোনো প্রজেক্ট নেই</div>`;
          $$("[data-zip]", list).forEach(b => b.onclick = () => act(b, async () => dl((await API.get(`/api/code/projects/${encodeURIComponent(b.dataset.zip)}/zip`)).file)));
          $$("[data-test]", list).forEach(b => b.onclick = () => act(b, async () => { const r = await API.post(`/api/code/projects/${encodeURIComponent(b.dataset.test)}/test`); view.innerHTML = `<div class="card glass"><h3>${r.passed ? "✅ টেস্ট পাস" : "❌ টেস্ট ফেইল"}</h3><code>${esc(r.command)}</code><pre>${esc(r.output)}</pre></div>`; }));
          $$("[data-open]", list).forEach(b => b.onclick = () => openProject(r.items.find(p => p.name === b.dataset.open)));
        };
        const openProject = p => {
          view.innerHTML = `<div class="card glass"><h3>📁 ${esc(p.name)}</h3><div class="row"><select id="pf" class="grow">${(p.files || []).map(x => `<option>${esc(x)}</option>`).join("")}</select><button class="btn sm" id="pfSave">💾 সংরক্ষণ</button></div><textarea id="pfc" class="code" rows="16" spellcheck="false"></textarea></div>`;
          const sel = $("#pf", view), ta = $("#pfc", view);
          const open = async () => { if (sel.value) ta.value = (await API.get(`/api/code/projects/${encodeURIComponent(p.name)}/file?path=${encodeURIComponent(sel.value)}`)).content; };
          sel.onchange = open; open();
          $("#pfSave", view).onclick = e => act(e.target, async () => { await API.put(`/api/code/projects/${encodeURIComponent(p.name)}/file`, { path: sel.value, content: ta.value }); toast("সংরক্ষিত", "ok"); });
        };
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/code/project", formData(f)); view.innerHTML = ""; view.appendChild(resultBox(`**${r.project}** তৈরি হয়েছে\n\n${r.description}\n\nফাইল:\n${r.files.map(x => "- " + x).join("\n")}\n\nচালানোর নিয়ম: \`${r.run}\``, { title: "প্রজেক্ট তৈরি" })); load(); }); };
        load();
      }],
    ], sub);
  },
};

/* ======================= CAMERA & VISION ======================= */
Views.camera = {
  title: "Camera & Vision", icon: "📷",
  render(v) {
    v.innerHTML = "";
    let stream = null, blob = null;
    const c = html(`<div class="grid c2">
      <div class="card glass"><div class="cam-box"><video autoplay playsinline muted></video><img class="hidden" alt=""><canvas class="hidden"></canvas></div>
        <div class="row" style="margin-top:.6em"><button class="btn primary" id="cStart">📷 ক্যামেরা চালু</button><button class="btn" id="cFlip">🔄</button><button class="btn ok" id="cSnap">⭕ ছবি তুলুন</button>
        <label class="btn">🖼 গ্যালারি<input type="file" accept="image/*" hidden id="cFile"></label><button class="btn" id="cNativeCamera" title="Android camera permission দিয়ে ক্যামেরা চালু করুন">📱 Android ক্যামেরা</button></div></div>
      <div class="card glass"><h3>বিশ্লেষণ</h3><div class="tabs" id="modes">${[["describe", "বর্ণনা"], ["objects", "বস্তু শনাক্ত"], ["ocr", "লেখা পড়া (OCR)"], ["document", "ডকুমেন্ট স্ক্যান"], ["translate", "অনুবাদ"], ["report", "রিপোর্ট"], ["edit_tips", "এডিট পরামর্শ"]].map(([k, l], i) => `<button class="btn sm ${i ? "" : "active"}" data-m="${k}">${l}</button>`).join("")}</div>
        <input id="cQ" placeholder="নির্দিষ্ট প্রশ্ন (ঐচ্ছিক): যেমন 'এটা কোন গাছ?'">
        <div class="row" style="margin-top:.6em"><button class="btn primary" id="cAnalyze">🔍 বিশ্লেষণ</button><button class="btn" id="cEnhance">✨ ছবি উন্নত করুন</button></div>
        <div id="cOut" style="margin-top:.7em"></div></div></div>`);
    const cmp = html(`<form class="card glass" style="margin-top:.9em"><h3>দুটি ছবির তুলনা</h3><div class="grid c2"><input type="file" name="file1" accept="image/*" required><input type="file" name="file2" accept="image/*" required></div><input name="question" placeholder="কী তুলনা করবেন? (ঐচ্ছিক)"><button class="btn primary">তুলনা করুন</button><div id="cmpOut"></div></form>`);
    v.append(c, cmp);
    const video = $("video", c), img = $("img", c), canvas = $("canvas", c), out = $("#cOut", c);
    let facing = "environment", mode = "describe";
    $$("[data-m]", c).forEach(b => b.onclick = () => { mode = b.dataset.m; $$("[data-m]", c).forEach(x => x.classList.toggle("active", x === b)); });
    const stop = () => { stream?.getTracks().forEach(t => t.stop()); stream = null; };
    const start = async () => {
      stop();
      if (!navigator.mediaDevices?.getUserMedia) return toast("এই WebView-তে লাইভ ক্যামেরা নেই। গ্যালারি বা Android Camera permission ব্যবহার করুন।", "error");
      try { stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: facing, width: { ideal: 1280 } } }); video.srcObject = stream; video.classList.remove("hidden"); img.classList.add("hidden"); }
      catch (e) { toast("ক্যামেরা অনুমতি পাওয়া যায়নি: " + e.message, "error"); }
    };
    const showBlob = b => { blob = b; img.src = URL.createObjectURL(b); img.classList.remove("hidden"); video.classList.add("hidden"); stop(); };
    $("#cStart", c).onclick = start;
    $("#cFlip", c).onclick = () => { facing = facing === "environment" ? "user" : "environment"; start(); };
    $("#cSnap", c).onclick = () => {
      if (!stream) return toast("আগে ক্যামেরা চালু করুন");
      canvas.width = video.videoWidth; canvas.height = video.videoHeight; canvas.getContext("2d").drawImage(video, 0, 0);
      canvas.toBlob(b => showBlob(b), "image/jpeg", .9);
    };
    $("#cFile", c).onchange = e => e.target.files[0] && showBlob(e.target.files[0]);
    $("#cNativeCamera", c).onclick = () => start();
    $("#cAnalyze", c).onclick = e => act(e.target, async () => {
      if (!blob) return toast("আগে ছবি তুলুন বা বেছে নিন");
      out.innerHTML = loading("ছবি বিশ্লেষণ করছি…");
      try {
        const r = await API.upload("/api/vision/analyze", { file: new File([blob], "photo.jpg", { type: blob.type || "image/jpeg" }), mode, question: $("#cQ", c).value });
        out.innerHTML = "";
        if (r.objects) out.appendChild(html(`<div class="list">${r.objects.map(o => `<div class="item"><b class="grow">${esc(o.name)}</b><span class="chip">${esc(o.position)}</span><span class="chip ${o.confidence === "high" ? "ok" : ""}">${esc(o.confidence)}</span></div>`).join("")}</div>`));
        else out.appendChild(resultBox(r.text ?? r.result, { title: r.engine ? `OCR: ${r.engine}` : "ফলাফল" }));
      } catch (er) { out.innerHTML = `⚠ ${esc(er.message)}`; }
    });
    $("#cEnhance", c).onclick = e => act(e.target, async () => {
      if (!blob) return toast("আগে ছবি বেছে নিন");
      const r = await API.upload("/api/vision/enhance", { file: new File([blob], "photo.jpg"), ops: "autocontrast,sharpen,brightness,color" });
      out.innerHTML = `<p>উন্নত ছবি:</p><img class="result-img" src="${esc(r.image)}"><a class="btn sm" href="${esc(r.image)}?dl=1">⬇ ডাউনলোড</a>`;
    });
    cmp.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.req("POST", "/api/vision/compare", new FormData(cmp)); $("#cmpOut", cmp).innerHTML = ""; $("#cmpOut", cmp).appendChild(resultBox(r.result, { title: "তুলনা" })); }); };
    App.onLeave = stop;
  },
};

/* ======================= IMAGE GENERATOR ======================= */
Views.image = {
  title: "Image Generator", icon: "🎨",
  render(v) {
    v.innerHTML = "";
    const f = html(`<form class="card glass"><h3>AI দিয়ে ছবি তৈরি (FREE - Pollinations.ai)</h3>
      <textarea name="prompt" placeholder="কী ধরনের ছবি চান? বাংলায়ও লিখতে পারেন। যেমন: সূর্যাস্তে সুন্দরবনে একটি বাঘ, সিনেমাটিক" required></textarea>
      <div class="grid c4"><select name="size"><option value="768x768">বর্গাকার 768</option><option value="1024x1024">বর্গাকার 1024</option><option value="1280x720">YouTube থাম্বনেইল 16:9</option><option value="1080x1350">Instagram পোস্ট 4:5</option><option value="720x1280">স্টোরি/রিল 9:16</option><option value="1500x500">ব্যানার</option></select>
      <select name="style"><option value="">স্টাইল: স্বাভাবিক</option><option>photorealistic</option><option>anime</option><option>digital art</option><option>3D render</option><option>watercolor painting</option><option>flat vector logo</option><option>cyberpunk neon</option></select>
      <input name="seed" type="number" placeholder="Seed (ঐচ্ছিক)"><label class="row" style="margin:0"><input type="checkbox" name="enhance_prompt" checked style="width:auto"> AI দিয়ে prompt উন্নত</label></div>
      <button class="btn primary">🎨 তৈরি করুন</button></form>`);
    const out = html(`<div style="margin-top:.9em"></div>`), gal = html(`<div class="media-grid" style="margin-top:.9em"></div>`);
    v.append(f, out, html(`<h3 style="margin-top:1em">সাম্প্রতিক ছবি</h3>`), gal);
    const loadGal = async () => { const r = await API.get("/api/generated"); gal.innerHTML = r.items.filter(i => /^img_.*\.(jpe?g|png)$/i.test(i.name) || /\.(jpe?g|png|webp)$/i.test(i.name)).slice(0, 24).map(i => `<a href="${esc(i.url)}" target="_blank"><img src="${esc(i.url)}" loading="lazy" alt=""></a>`).join("") || `<div class="empty">এখনও নেই</div>`; };
    f.onsubmit = async e => {
      e.preventDefault(); const d = formData(f); const [w, h] = d.size.split("x").map(Number);
      out.innerHTML = loading("ছবি তৈরি হচ্ছে… (২০-৬০ সেকেন্ড)");
      try {
        const r = await API.post("/api/image/generate", { prompt: d.prompt + (d.style ? `, ${d.style} style` : ""), width: w, height: h, seed: d.seed, enhance_prompt: f.enhance_prompt.checked });
        out.innerHTML = `<div class="card glass"><img class="result-img" src="${esc(r.image)}"><p class="small muted">${esc(r.prompt)}</p><a class="btn sm" href="${esc(r.image)}?dl=1">⬇ ডাউনলোড</a></div>`; loadGal();
      } catch (er) { out.innerHTML = `<div class="card glass">⚠ ${esc(er.message)}</div>`; }
    };
    loadGal().catch(() => {});
  },
};

/* ======================= VIDEO TOOLS ======================= */
Views.video = {
  title: "Video Tools", icon: "🎬",
  render(v, sub) {
    tabbed(v, [
      ["analyze", "ভিডিও বিশ্লেষণ", el => {
        const f = html(`<form class="card glass"><h3>ভিডিও/অডিও আপলোড (ffmpeg দিয়ে প্রসেস হয়)</h3><input type="file" name="file" accept="video/*,audio/*" required>
          <div class="grid c2" style="margin-top:.6em"><select name="action"><option value="summary">সারসংক্ষেপ (ফ্রেম + অডিও)</option><option value="transcribe">অডিও থেকে লেখা (Transcript)</option><option value="scenes">দৃশ্য পরিবর্তন শনাক্ত</option><option value="trim">কাটুন (Trim)</option><option value="compress">সাইজ কমান (Compress)</option></select>
          <input name="question" placeholder="প্রশ্ন (ঐচ্ছিক)"></div>
          <div class="row"><input name="start" type="number" step=".1" placeholder="শুরু (সেকেন্ড)" style="width:auto"><input name="end" type="number" step=".1" placeholder="শেষ (সেকেন্ড)" style="width:auto"><input name="frames" type="number" value="6" min="2" max="12" style="width:auto" title="ফ্রেম সংখ্যা"></div>
          <button class="btn primary">প্রসেস করুন</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => {
          e.preventDefault(); out.innerHTML = loading("ভিডিও প্রসেস হচ্ছে… বড় ফাইলে কয়েক মিনিট লাগতে পারে");
          try {
            const r = await API.req("POST", "/api/video/analyze", new FormData(f), { timeout: 900000 });
            out.innerHTML = "";
            if (r.file) out.innerHTML = `<div class="card glass">✅ সম্পন্ন <video src="${esc(r.file)}" controls style="width:100%;margin-top:.5em"></video><a class="btn sm" href="${esc(r.file)}?dl=1">⬇ ডাউনলোড</a></div>`;
            else if (r.scenes) out.appendChild(resultBox(`মোট দৈর্ঘ্য: ${r.duration?.toFixed?.(1)} সেকেন্ড\n\nদৃশ্য পরিবর্তন (সেকেন্ড):\n${r.scenes.map(s => "- " + s).join("\n") || "পাওয়া যায়নি"}`, { title: "দৃশ্য" }));
            else if (r.transcript !== undefined) out.appendChild(resultBox(r.transcript, { title: "Transcript" }));
            else out.appendChild(resultBox(r.summary + (r.transcript ? `\n\n### অডিও ট্রান্সক্রিপ্ট\n${r.transcript}` : ""), { title: `সারসংক্ষেপ (${Math.round(r.duration || 0)} সেকেন্ড)` }));
          } catch (er) { out.innerHTML = `<div class="card glass">⚠ ${esc(er.message)}</div>`; }
        };
        el.append(f, out);
      }],
      ["script", "স্ক্রিপ্ট ও আইডিয়া", el => {
        const f = html(`<form class="card glass"><h3>ভিডিও স্ক্রিপ্ট তৈরি</h3><input name="topic" placeholder="বিষয়" required><div class="grid c2"><select name="platform"><option>YouTube</option><option>YouTube Shorts</option><option>Facebook Reels</option><option>TikTok</option><option>Instagram Reels</option></select><input name="length" value="1 মিনিট"></div><button class="btn primary">তৈরি</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/video/script", formData(f)); out.innerHTML = ""; out.appendChild(resultBox(r.script, { title: "স্ক্রিপ্ট" })); }); };
        el.append(f, out);
      }],
      ["find", "ভিডিও খুঁজুন", el => { Views.search.render(el, "videos"); }],
    ], sub);
  },
};
