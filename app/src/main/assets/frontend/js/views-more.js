/* eLu JaRViS - More views: File Manager, Education, Smart Home, Automation, Data Analysis, Communication, Security, Creative */

/* ======================= FILE MANAGER ======================= */
Views.files = {
  title: "File Manager", icon: "📁",
  render(v) {
    let root = "storage", path = "";
    v.innerHTML = "";
    const c = html(`<div class="card glass">
      <div class="row"><select id="fRoot" style="width:auto"><option value="storage">ফোন স্টোরেজ</option><option value="jarvis">JARVIS ডেটা</option></select>
        <input id="fQ" class="grow" placeholder="ফাইল খুঁজুন (নাম দিয়ে)…"><button class="btn sm" id="fUp">⬆</button></div>
      <div class="row" style="margin-top:.6em"><span class="small muted grow ellipsis" id="fPath">/</span>
        <button class="btn sm" id="fNew">+ ফোল্ডার</button><label class="btn sm">⬆ আপলোড<input type="file" hidden id="fUpload" multiple></label><button class="btn sm" id="fOrg">🗂 গুছিয়ে দাও</button></div>
      <div class="small muted" id="fUsage" style="margin-top:.4em"></div>
      <div class="list" id="fList" style="margin-top:.6em"></div></div>`);
    v.appendChild(c);
    const list = $("#fList", c);
    const icon = i => i.dir ? "📁" : /\.(jpe?g|png|gif|webp)$/i.test(i.name) ? "🖼" : /\.(mp4|mkv|webm|3gp)$/i.test(i.name) ? "🎬" : /\.(mp3|m4a|wav|ogg|opus)$/i.test(i.name) ? "🎵" : /\.pdf$/i.test(i.name) ? "📕" : /\.(docx?|txt|md)$/i.test(i.name) ? "📄" : /\.(xlsx?|csv)$/i.test(i.name) ? "📊" : /\.apk$/i.test(i.name) ? "📦" : "📃";
    const render = items => {
      list.innerHTML = items.map(i => `<div class="item"><span>${icon(i)}</span><div class="grow ellipsis" style="cursor:pointer" data-open="${esc(i.path)}" data-dir="${i.dir ? 1 : 0}">${esc(i.name)}<div class="small muted">${i.dir ? "ফোল্ডার" : fmtBytes(i.size)} · ${fmtTime(i.modified)}</div></div><button class="btn sm" data-menu="${esc(i.path)}">⋮</button></div>`).join("") || `<div class="empty">খালি</div>`;
      $$("[data-open]", list).forEach(e => e.onclick = () => e.dataset.dir === "1" ? (path = e.dataset.open, load()) : preview(items.find(x => x.path === e.dataset.open)));
      $$("[data-menu]", list).forEach(b => b.onclick = () => menu(items.find(x => x.path === b.dataset.menu)));
    };
    const load = async () => {
      list.innerHTML = loading();
      try {
        const r = await API.get(`/api/files?root=${root}&path=${encodeURIComponent(path)}`);
        $("#fPath", c).textContent = "/" + (r.path || "");
        const u = r.usage && r.usage[root]; $("#fUsage", c).textContent = u ? `স্টোরেজ: ${fmtBytes(u.used)} / ${fmtBytes(u.total)} ব্যবহৃত (খালি ${fmtBytes(u.free)})` : "";
        render(r.items);
      } catch (e) { list.innerHTML = `<div class="empty">⚠ ${esc(e.message)}<br><span class="small">Android Settings থেকে Files and media / All files access অনুমতি দিন।</span></div>`; }
    };
    const url = (p, dl) => `/api/files/download?root=${root}&path=${encodeURIComponent(p)}${dl ? "&dl=1" : ""}`;
    const preview = async i => {
      if (/\.(jpe?g|png|gif|webp)$/i.test(i.name)) return modal(`<img class="result-img" src="${url(i.path)}"><div class="row"><a class="btn sm" href="${url(i.path, 1)}">⬇</a><button class="btn sm" data-close>বন্ধ</button></div>`);
      if (/\.(mp4|webm|mkv|3gp)$/i.test(i.name)) return modal(`<video src="${url(i.path)}" controls style="width:100%"></video><button class="btn sm" data-close>বন্ধ</button>`);
      if (/\.(mp3|m4a|wav|ogg|opus)$/i.test(i.name)) return modal(`<audio src="${url(i.path)}" controls style="width:100%"></audio><button class="btn sm" data-close>বন্ধ</button>`);
      const box = html(`<div><h3>${esc(i.name)}</h3><div>${loading("পড়ছি…")}</div><div class="row"><button class="btn sm primary" data-sum>🤖 সারসংক্ষেপ</button><a class="btn sm" href="${url(i.path, 1)}">⬇</a><button class="btn sm" data-close>বন্ধ</button></div></div>`);
      modal(box);
      try { const d = (await API.get(`/api/files/read?root=${root}&path=${encodeURIComponent(i.path)}`)).doc; $("div", box).outerHTML; box.children[1].innerHTML = `<pre style="max-height:50vh">${esc(d.text.slice(0, 20000))}</pre>`; }
      catch (e) { box.children[1].textContent = "প্রিভিউ সম্ভব নয়: " + e.message; }
      $("[data-sum]", box).onclick = e => act(e.target, async () => { const r = await API.post("/api/documents/analyze", { path: i.path, summarize: true }); box.children[1].innerHTML = md(r.doc.summary); });
    };
    const op = async (data, msg) => { const r = await API.post("/api/files/op", { root, ...data }); if (r.pending_confirmation) toast("অনুমোদনের জন্য নোটিফিকেশন দেখুন"); else toast(msg || "সম্পন্ন", "ok"); load(); return r; };
    const menu = i => {
      const m = html(`<div><h3>${esc(i.name)}</h3><div class="grid c2">
        <button class="btn" data-a="rename">✎ নাম পরিবর্তন</button><button class="btn" data-a="move">➜ সরান</button><button class="btn" data-a="copy">⧉ কপি</button>
        ${i.dir ? "" : `<a class="btn" href="${url(i.path, 1)}">⬇ ডাউনলোড</a><button class="btn" data-a="share">↗ শেয়ার</button><button class="btn" data-a="scan">🛡 নিরাপত্তা স্ক্যান</button>`}
        <button class="btn danger" data-a="delete">🗑 মুছুন (Trash)</button></div><button class="btn sm" data-close style="margin-top:.6em">বন্ধ</button></div>`);
      const close = modal(m);
      $$("[data-a]", m).forEach(b => b.onclick = async () => {
        const a = b.dataset.a;
        try {
          if (a === "rename") { const n = prompt("নতুন নাম", i.name); if (n) await op({ op: "rename", path: i.path, name: n }); }
          if (a === "move" || a === "copy") { const d = prompt("গন্তব্য ফোল্ডার (যেমন: Download/new)", path); if (d !== null) await op({ op: a, path: i.path, dest: d }); }
          if (a === "delete" && await confirmBox(`"${i.name}" ট্র্যাশে সরাবেন?`)) await op({ op: "delete", path: i.path }, "ট্র্যাশে সরানো হয়েছে");
          if (a === "share") await op({ op: "share", path: i.path });
          if (a === "scan") { const blob = await (await fetch(url(i.path))).blob(); const r = await API.upload("/api/security/file", { file: new File([blob], i.name) }); return modal(resultBox(`**${r.result.verdict}** (ঝুঁকি ${r.result.risk_score}/100)\n\nধরন: ${r.result.detected_type}\n\nSHA256: \`${r.result.sha256}\`\n\n${(r.result.reasons || []).map(x => "- " + x).join("\n")}`, { title: "স্ক্যান ফলাফল" })); }
          close();
        } catch (e) { toast(e.message, "error"); }
      });
    };
    $("#fRoot", c).onchange = e => { root = e.target.value; path = ""; load(); };
    $("#fUp", c).onclick = () => { path = path.split("/").slice(0, -1).join("/"); load(); };
    $("#fNew", c).onclick = async () => { const n = prompt("নতুন ফোল্ডারের নাম"); if (n) await op({ op: "mkdir", path: (path ? path + "/" : "") + n }).catch(e => toast(e.message, "error")); };
    $("#fUpload", c).onchange = async e => { for (const f of e.target.files) await API.upload("/api/files/upload", { file: f, path, root }).catch(er => toast(er.message, "error")); toast("আপলোড সম্পন্ন", "ok"); load(); };
    $("#fOrg", c).onclick = e => act(e.target, async () => {
      const r = await API.post("/api/files/op", { op: "organize", path, root, dry_run: true });
      if (!r.moved) return toast("গোছানোর মতো ফাইল নেই");
      if (await confirmBox(`${r.moved}টি ফাইল ধরন অনুযায়ী (Images/Videos/Documents…) ফোল্ডারে সাজানো হবে। চালিয়ে যাবেন?`)) await op({ op: "organize", path }, "ফাইল গুছানো হয়েছে");
    });
    $("#fQ", c).oninput = debounce(async e => { const q = e.target.value.trim(); if (!q) return load(); list.innerHTML = loading("খুঁজছি…"); try { render((await API.get(`/api/files/search?root=${root}&q=${encodeURIComponent(q)}`)).items); } catch (er) { list.innerHTML = esc(er.message); } }, 500);
    load();
  },
};

/* ======================= EDUCATION ======================= */
Views.education = {
  title: "Education", icon: "🎓",
  render(v, sub) {
    tabbed(v, [
      ["tutor", "AI শিক্ষক", el => {
        const f = html(`<form class="card glass"><div class="row"><select name="mode" style="width:auto">
          <option value="explain">সহজ ব্যাখ্যা</option><option value="math">গণিত ধাপে ধাপে</option><option value="notes">নোট তৈরি</option><option value="summary">বই/অধ্যায় সারাংশ</option><option value="grammar">ব্যাকরণ</option><option value="translate">অনুবাদ</option><option value="check_answer">উত্তর যাচাই</option><option value="routine">পড়ার রুটিন</option><option value="exercise">অনুশীলনী</option><option value="exam">পরীক্ষার প্রস্তুতি</option><option value="english">ইংরেজি শেখা</option><option value="arabic">আরবি শেখা</option><option value="science">বিজ্ঞান</option><option value="history">ইতিহাস</option></select></div>
          <textarea name="text" placeholder="প্রশ্ন, বিষয় বা লেখা দিন… যেমন: সালোকসংশ্লেষণ কী?" required></textarea><button class="btn primary">জিজ্ঞেস করুন</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/edu/tutor", formData(f)); out.innerHTML = ""; out.appendChild(resultBox(r.result, { title: "শিক্ষক" })); }); };
        el.append(f, out);
      }],
      ["quiz", "কুইজ", el => {
        const f = html(`<form class="card glass"><div class="grid c4"><input name="subject" placeholder="বিষয় (যেমন: পদার্থবিজ্ঞান)" required><input name="topic" placeholder="অধ্যায়/টপিক" required>
          <select name="count"><option>5</option><option>10</option><option>15</option></select><select name="level"><option value="easy">সহজ</option><option value="medium" selected>মাঝারি</option><option value="hard">কঠিন</option></select></div><button class="btn primary">কুইজ তৈরি</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => {
          e.preventDefault();
          await act(e.submitter, async () => {
            const q = await API.post("/api/edu/quiz", formData(f));
            const answers = {};
            out.innerHTML = "";
            const box = html(`<div class="card glass"><h3>${esc(q.subject)} - ${esc(q.topic)}</h3></div>`);
            q.questions.forEach((x, i) => {
              const qe = html(`<div class="quiz-q"><p><b>${i + 1}. ${esc(x.q)}</b></p>${x.options.map((o, j) => `<label class="row" style="margin:.2em 0"><input type="radio" name="q${i}" value="${j}" style="width:auto"> ${esc(o)}</label>`).join("")}<div class="small explain hidden"></div></div>`);
              $$("input", qe).forEach(r => r.onchange = () => answers[i] = +r.value);
              box.appendChild(qe);
            });
            const sb = html(`<button class="btn primary">জমা দিন</button>`);
            sb.onclick = async () => {
              let score = 0;
              $$(".quiz-q", box).forEach((qe, i) => {
                const x = q.questions[i], okA = answers[i] === x.answer; if (okA) score++;
                const ex = $(".explain", qe); ex.classList.remove("hidden");
                ex.innerHTML = `${okA ? "✅ সঠিক" : `❌ সঠিক উত্তর: ${esc(x.options[x.answer])}`}${x.explain ? " - " + esc(x.explain) : ""}`;
              });
              sb.disabled = true;
              box.appendChild(html(`<h3>স্কোর: ${score} / ${q.questions.length}</h3>`));
              await API.post("/api/edu/score", { subject: q.subject, topic: q.topic, score, total: q.questions.length }).catch(() => {});
            };
            box.appendChild(sb); out.appendChild(box);
          });
        };
        el.append(f, out);
      }],
      ["progress", "অগ্রগতি", async el => {
        const r = await API.get("/api/edu/progress");
        el.innerHTML = `<div class="card glass"><h3>বিষয়ভিত্তিক অগ্রগতি</h3>${r.subjects.map(s => `<div style="margin:.6em 0"><div class="row between"><span>${esc(s.subject)}</span><span class="small">${s.percent}% · ${s.attempts} বার</span></div><div class="progress"><span style="width:${s.percent}%"></span></div></div>`).join("") || `<div class="empty">এখনও কোনো কুইজ দেওয়া হয়নি</div>`}</div>
          <div class="card glass list" style="margin-top:.8em">${r.recent.map(x => `<div class="item"><div class="grow">${esc(x.subject)} - ${esc(x.topic)}<div class="small muted">${fmtTime(x.created_at)}</div></div><b>${x.score}/${x.total}</b></div>`).join("")}</div>`;
      }],
    ], sub);
  },
};

/* ======================= SMART HOME ======================= */
Views.smarthome = {
  title: "Smart Home", icon: "🏠",
  render(v) {
    v.innerHTML = "";
    const top = html(`<div class="card glass"><div class="row between"><h3>ডিভাইস</h3><div class="row"><button class="btn sm" id="shCheck">🩺 সব চেক</button><button class="btn sm primary" id="shAdd">+ ডিভাইস যোগ</button></div></div>
      <p class="small muted">শুধু আসল ডিভাইস কাজ করবে: Home Assistant, Tasmota, Shelly, ESPHome বা যেকোনো HTTP API ডিভাইস। ফোন ও ডিভাইস একই Wi-Fi-তে থাকতে হবে। কমান্ড ব্যর্থ হলে JARVIS সত্যি সত্যি ব্যর্থতা দেখাবে।</p>
      <div class="grid c3" id="shList"></div></div>`);
    v.appendChild(top);
    const list = $("#shList", top);
    const load = async () => {
      const r = await API.get("/api/devices");
      list.innerHTML = r.items.map(d => `<div class="card glass device"><div class="row between"><b>${esc(d.name)}</b><span class="chip" id="st${d.id}">${esc(d.state || "?")}</span></div><div class="small muted">${esc(d.room || "")} · ${esc(d.kind)} · ${esc(d.protocol)}</div>
        <div class="row" style="margin-top:.5em"><button class="btn sm ok" data-c="on" data-id="${d.id}">চালু</button><button class="btn sm" data-c="off" data-id="${d.id}">বন্ধ</button><button class="btn sm" data-c="toggle" data-id="${d.id}">⇄</button><button class="btn sm" data-c="status" data-id="${d.id}">?</button><button class="btn sm danger" data-del="${d.id}">✕</button></div>
        ${["light", "fan"].includes(d.kind) ? `<input type="range" min="0" max="100" value="50" data-set="${d.id}" title="মাত্রা">` : ""}</div>`).join("") || `<div class="empty">কোনো ডিভাইস যোগ করা হয়নি</div>`;
      const ctl = async (id, action, value, btn) => act(btn, async () => {
        const r = await API.post(`/api/devices/${id}/control`, { action, value });
        if (r.pending_confirmation) return toast("অনুমোদন প্রয়োজন - নোটিফিকেশন দেখুন");
        $("#st" + id).textContent = r.state; toast(`${r.device}: ${r.state}`, "ok");
      });
      $$("[data-c]", list).forEach(b => b.onclick = () => ctl(b.dataset.id, b.dataset.c, null, b));
      $$("[data-set]", list).forEach(s => s.onchange = () => ctl(s.dataset.set, "set", +s.value));
      $$("[data-del]", list).forEach(b => b.onclick = async () => { if (await confirmBox("ডিভাইসটি সরাবেন?")) { await API.del(`/api/devices/${b.dataset.del}`); load(); } });
    };
    $("#shCheck", top).onclick = e => act(e.target, async () => {
      const r = await API.get("/api/devices/check");
      r.items.forEach(d => { const el = $("#st" + d.id); if (el) { el.textContent = d.ok ? d.state : "অপ্রাপ্য"; el.className = "chip " + (d.ok ? "ok" : "danger"); } });
      toast(`${r.items.filter(d => d.ok).length}/${r.items.length} ডিভাইস সাড়া দিয়েছে`);
    });
    $("#shAdd", top).onclick = () => {
      const f = html(`<form><h3>ডিভাইস যোগ</h3><div class="grid c2"><input name="name" placeholder="নাম (যেমন: বেডরুম লাইট)" required><input name="room" placeholder="রুম">
        <select name="kind"><option value="light">লাইট</option><option value="fan">ফ্যান</option><option value="ac">AC</option><option value="tv">TV</option><option value="lock">লক</option><option value="speaker">স্পিকার</option><option value="sensor">সেন্সর</option><option value="other">অন্যান্য</option></select>
        <select name="protocol"><option value="homeassistant">Home Assistant</option><option value="tasmota">Tasmota</option><option value="shelly">Shelly</option><option value="esphome">ESPHome</option><option value="http">Generic HTTP</option></select></div>
        <div id="pf"></div><div class="row" style="justify-content:flex-end"><button type="button" class="btn" data-close>বাতিল</button><button class="btn primary">যোগ করুন</button></div></form>`);
      const P = {
        homeassistant: `<label>Entity ID<input name="entity_id" placeholder="light.bedroom" required></label><button type="button" class="btn sm" id="haList">Home Assistant থেকে তালিকা আনুন</button><div id="haOut" class="list" style="max-height:30vh;overflow:auto"></div>`,
        tasmota: `<label>IP/Host<input name="host" placeholder="192.168.0.50" required></label>`,
        shelly: `<label>IP/Host<input name="host" placeholder="192.168.0.51" required></label><label>Generation<select name="gen"><option value="1">Gen1</option><option value="2">Gen2/Plus</option></select></label>`,
        esphome: `<label>IP/Host<input name="host" required></label><label>Domain<select name="domain"><option>switch</option><option>light</option><option>fan</option></select></label><label>Entity name (object id)<input name="ename" required></label>`,
        http: `<label>Method<select name="method"><option>GET</option><option>POST</option></select></label><label>ON URL<input name="on_url"></label><label>OFF URL<input name="off_url"></label><label>Status URL<input name="status_url"></label><label>Set URL ({value} বসান)<input name="set_url"></label>`,
      };
      const close = modal(f);
      const sw = () => {
        $("#pf", f).innerHTML = P[f.protocol.value];
        const hb = $("#haList", f);
        if (hb) hb.onclick = e => act(e.target, async () => { const r = await API.get("/api/devices/homeassistant"); $("#haOut", f).innerHTML = r.items.map(x => `<div class="item" style="cursor:pointer" data-e="${esc(x.entity_id)}">${esc(x.name || x.entity_id)} <span class="small muted">${esc(x.entity_id)} · ${esc(x.state)}</span></div>`).join(""); $$("[data-e]", f).forEach(i => i.onclick = () => f.entity_id.value = i.dataset.e); });
      };
      f.protocol.onchange = sw; sw();
      f.onsubmit = async e => {
        e.preventDefault(); const d = formData(f);
        const base = ["name", "room", "kind", "protocol"], cfg = {};
        Object.entries(d).forEach(([k, val]) => { if (!base.includes(k) && val) cfg[k === "ename" ? "name" : k] = val; });
        await act(e.submitter, async () => { await API.post("/api/devices", { name: d.name, room: d.room, kind: d.kind, protocol: d.protocol, config: cfg }); close(); load(); });
      };
    };
    load().catch(e => toast(e.message, "error"));
  },
};

/* ======================= AUTOMATION ======================= */
Views.automation = {
  title: "Automation", icon: "⚡",
  render(v) {
    v.innerHTML = "";
    const f = html(`<form class="card glass"><h3>নতুন অটোমেশন</h3><div class="grid c2"><input name="name" placeholder="নাম (যেমন: সকালের রিপোর্ট)" required>
      <div class="row"><select name="trigger_type" style="width:auto"><option value="daily">প্রতিদিন নির্দিষ্ট সময়ে</option><option value="interval">প্রতি X মিনিট পর</option><option value="battery_below">ব্যাটারি X% এর নিচে</option></select><input name="trigger_value" placeholder="07:30" required class="grow"></div>
      <select name="action_type"><option value="notify">নোটিফিকেশন</option><option value="speak">জোরে বলা (TTS)</option><option value="ai_prompt">AI কমান্ড চালানো</option><option value="daily_report">রিপোর্ট পাঠানো</option><option value="organize_folder">ফোল্ডার গোছানো</option><option value="device">স্মার্ট ডিভাইস কন্ট্রোল</option><option value="device_check">ডিভাইস হেলথ চেক</option><option value="webhook">Webhook URL কল</option></select>
      <input name="action_value" placeholder="বার্তা / AI prompt / ফোল্ডার / URL"></div>
      <p class="small muted" id="aHint">যেমন: প্রতিদিন 07:30 → AI কমান্ড: "আজকের আবহাওয়া ও খবর সংক্ষেপে বলো"</p><button class="btn primary">যোগ করুন</button></form>`);
    const list = html(`<div class="card glass list" style="margin-top:.8em"></div>`), logs = html(`<div class="card glass" style="margin-top:.8em"><h3>লগ</h3><div class="list"></div></div>`);
    v.append(f, list, logs);
    const hints = { daily: "সময় দিন 24-ঘণ্টা ফরম্যাটে, যেমন 21:00", interval: "মিনিট সংখ্যা, যেমন 60", battery_below: "শতাংশ, যেমন 20" };
    const ahints = { device: 'JSON: {"device_id":1,"action":"off"}', daily_report: "1 = দৈনিক, 7 = সাপ্তাহিক", organize_folder: "যেমন: Download", webhook: "https://..." };
    f.trigger_type.onchange = () => f.trigger_value.placeholder = hints[f.trigger_type.value];
    f.action_type.onchange = () => f.action_value.placeholder = ahints[f.action_type.value] || "বার্তা / AI prompt";
    const load = async () => {
      const r = await API.get("/api/automations");
      list.innerHTML = r.items.map(a => `<div class="item"><input type="checkbox" data-en="${a.id}" ${a.enabled ? "checked" : ""} style="width:auto"><div class="grow">${esc(a.name)}<div class="small muted">${esc(a.trigger_type)}: ${esc(a.trigger_value)} → ${esc(a.action_type)} ${a.last_run ? "· শেষ: " + fmtTime(a.last_run) : ""}</div></div><button class="btn sm" data-run="${a.id}">▶</button><button class="btn sm danger" data-del="${a.id}">✕</button></div>`).join("") || `<div class="empty">কোনো অটোমেশন নেই</div>`;
      $(".list", logs).innerHTML = r.logs.map(l => `<div class="item"><span>${l.success ? "✅" : "❌"}</span><div class="grow small">${esc(l.name || "")} - ${esc((l.result || "").slice(0, 160))}</div><span class="small muted">${fmtTime(l.created_at)}</span></div>`).join("") || `<div class="empty">লগ নেই</div>`;
      $$("[data-en]", list).forEach(c => c.onchange = () => API.patch(`/api/automations/${c.dataset.en}`, { enabled: c.checked }));
      $$("[data-run]", list).forEach(b => b.onclick = () => act(b, async () => { const r = await API.post(`/api/automations/${b.dataset.run}/run`); toast(r.success ? "সফল: " + String(r.result).slice(0, 80) : "ব্যর্থ: " + r.result, r.success ? "ok" : "error", 6000); load(); }));
      $$("[data-del]", list).forEach(b => b.onclick = async () => { await API.del(`/api/automations/${b.dataset.del}`); load(); });
    };
    f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, () => API.post("/api/automations", formData(f))); f.reset(); load(); };
    load().catch(e => toast(e.message, "error"));
  },
};

/* ======================= DATA ANALYSIS & CALCULATOR ======================= */
Views.data = {
  title: "Data Analysis", icon: "📊",
  render(v, sub) {
    tabbed(v, [
      ["calc", "ক্যালকুলেটর", el => {
        const c = html(`<div class="grid c2"><div class="card glass"><input id="expr" class="calc-display" placeholder="যেমন: ২৫০০ * ১৫% বা sqrt(144) + sin(30)"><div class="calc-result" id="res">0</div>
          <div class="calc-keys">${["7", "8", "9", "/", "4", "5", "6", "*", "1", "2", "3", "-", "0", ".", "%", "+", "(", ")", "^", "sqrt(", "C", "⌫", "π", "="].map(k => `<button class="btn ${k === "=" ? "primary" : ""}" data-k="${k}">${k}</button>`).join("")}</div></div>
          <div class="card glass"><div class="row between"><h3>ইতিহাস</h3><button class="btn sm" id="hc">মুছুন</button></div><div class="list" id="hist"></div></div></div>`);
        el.appendChild(c);
        const ex = $("#expr", c);
        const calc = async () => { try { const r = await API.post("/api/calc", { expression: ex.value }); $("#res", c).textContent = r.result; hist(); } catch (e) { $("#res", c).textContent = "ত্রুটি: " + e.message; } };
        const hist = async () => { const r = await API.get("/api/calc/history"); $("#hist", c).innerHTML = r.items.map(h => `<div class="item" style="cursor:pointer" data-e="${esc(h.expression)}"><div class="grow small">${esc(h.expression)}</div><b>${esc(h.result)}</b></div>`).join(""); $$("[data-e]", c).forEach(i => i.onclick = () => ex.value = i.dataset.e); };
        $$("[data-k]", c).forEach(b => b.onclick = () => { const k = b.dataset.k; if (k === "=") return calc(); if (k === "C") { ex.value = ""; $("#res", c).textContent = "0"; return; } if (k === "⌫") { ex.value = ex.value.slice(0, -1); return; } ex.value += k === "π" ? "pi" : k; });
        ex.onkeydown = e => { if (e.key === "Enter") calc(); };
        $("#hc", c).onclick = async () => { await API.del("/api/calc/history"); hist(); };
        hist();
      }],
      ["convert", "একক ও মুদ্রা", el => {
        const f = html(`<form class="card glass"><h3>একক রূপান্তর</h3><div class="grid c4"><input name="value" type="number" step="any" value="1" required><input name="from" placeholder="থেকে (km, kg, bigha, c, gb…)" required><input name="to" placeholder="এ (mile, lb, katha, f, mb…)" required><button class="btn primary">রূপান্তর</button></div><div class="calc-result" id="r1"></div></form>`);
        const g = html(`<form class="card glass" style="margin-top:.8em"><h3>মুদ্রা (লাইভ রেট)</h3><div class="grid c4"><input name="value" type="number" step="any" value="100" required><input name="from" value="USD" required><input name="to" value="BDT" required><button class="btn primary">রূপান্তর</button></div><div class="calc-result" id="r2"></div></form>`);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = (await API.post("/api/calc/convert", formData(f))).result; $("#r1", f).textContent = `${r.value} ${r.from} = ${r.result} ${r.to}`; }); };
        g.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = (await API.post("/api/calc/convert", { ...formData(g), currency: true })).result; $("#r2", g).textContent = `${r.amount ?? g.value.value} ${r.from} = ${r.result} ${r.to}${r.rate ? ` (রেট ${r.rate})` : ""}`; }); };
        el.append(f, g);
      }],
      ["finance", "আর্থিক হিসাব", el => {
        const mk = (kind, title, fields) => {
          const f = html(`<form class="card glass"><h3>${title}</h3><div class="grid c4">${fields.map(([n, l]) => `<input name="${n}" type="number" step="any" placeholder="${l}" required>`).join("")}<button class="btn primary">হিসাব</button></div><div class="md" data-o></div></form>`);
          f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = (await API.post("/api/calc/finance", { ...formData(f), kind })).result; $("[data-o]", f).innerHTML = md(Object.entries(r).map(([k, x]) => `- **${k}**: ${typeof x === "number" ? x.toLocaleString("en-IN") : x}`).join("\n")); }); };
          return f;
        };
        el.append(mk("emi", "লোন EMI", [["principal", "লোনের পরিমাণ"], ["rate", "বার্ষিক সুদ %"], ["months", "মাস"]]),
          mk("compound", "চক্রবৃদ্ধি সুদ / সঞ্চয়", [["principal", "মূলধন"], ["rate", "বার্ষিক সুদ %"], ["years", "বছর"]]),
          mk("percent", "শতাংশ", [["part", "অংশ"], ["whole", "মোট"]]),
          mk("change", "শতাংশ পরিবর্তন / লাভ-ক্ষতি", [["old", "পুরোনো/ক্রয় মূল্য"], ["new", "নতুন/বিক্রয় মূল্য"]]));
      }],
      ["expenses", "খরচ ও বাজেট", async el => {
        const month = new Date().toISOString().slice(0, 7);
        const c = html(`<div><form class="card glass" id="ef"><div class="grid c4"><input name="amount" type="number" step="any" placeholder="টাকা" required><select name="kind"><option value="expense">খরচ</option><option value="income">আয়</option></select>
          <select name="category"><option value="food">খাবার</option><option value="transport">যাতায়াত</option><option value="bills">বিল</option><option value="shopping">কেনাকাটা</option><option value="health">স্বাস্থ্য</option><option value="education">শিক্ষা</option><option value="rent">ভাড়া</option><option value="salary">বেতন</option><option value="business">ব্যবসা</option><option value="other">অন্যান্য</option></select><input name="note" placeholder="নোট"></div><button class="btn primary">যোগ করুন</button></form>
          <div class="row" style="margin:.8em 0"><input type="month" id="em" value="${month}" style="width:auto"><input id="bud" type="number" placeholder="মাসিক বাজেট" style="width:auto"><button class="btn sm" id="bs">বাজেট সেট</button><button class="btn sm" id="ex">⬇ Excel</button></div>
          <div class="grid c3" id="sum"></div><div class="grid c2" style="margin-top:.8em"><div class="card glass"><h3>ক্যাটাগরি</h3><canvas id="pie" height="220"></canvas></div><div class="card glass"><h3>দৈনিক খরচ</h3><canvas id="bar" height="220"></canvas></div></div>
          <div class="card glass list" id="el" style="margin-top:.8em"></div></div>`);
        el.appendChild(c);
        const load = async () => {
          const m = $("#em", c).value, r = await API.get(`/api/expenses?month=${m}`), s = r.summary;
          $("#sum", c).innerHTML = `<div class="hud-stat card glass"><div class="k">আয়</div><div class="v">৳${s.income}</div></div><div class="hud-stat card glass"><div class="k">খরচ</div><div class="v">৳${s.expense}</div></div><div class="hud-stat card glass"><div class="k">${s.budget ? "বাজেট বাকি" : "ব্যালেন্স"}</div><div class="v">৳${s.budget ? s.budget_left : s.balance}</div></div>${s.alert ? `<div class="pending-card" style="grid-column:1/-1">⚠ ${esc(s.alert)}</div>` : ""}`;
          if (s.budget) $("#bud", c).value = s.budget;
          Charts.pie($("#pie", c), Object.keys(s.by_category), Object.values(s.by_category));
          Charts.bar($("#bar", c), Object.keys(s.by_day), Object.values(s.by_day));
          $("#el", c).innerHTML = r.items.map(x => `<div class="item"><span class="chip ${x.kind === "income" ? "ok" : ""}">${esc(x.category)}</span><div class="grow">${esc(x.note || "")}<div class="small muted">${fmtDate(x.spent_at)}</div></div><b>${x.kind === "income" ? "+" : "-"}৳${x.amount}</b><button class="btn sm danger" data-del="${x.id}">✕</button></div>`).join("") || `<div class="empty">এই মাসে কোনো এন্ট্রি নেই</div>`;
          $$("[data-del]", c).forEach(b => b.onclick = async () => { await API.del(`/api/expenses/${b.dataset.del}`); load(); });
        };
        $("#ef", c).onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/expenses", formData(e.target)); if (r.summary?.alert) toast(r.summary.alert, "error", 6000); }); e.target.reset(); load(); };
        $("#em", c).onchange = load;
        $("#bs", c).onclick = e => act(e.target, async () => { await API.post("/api/budget", { month: $("#em", c).value, amount: $("#bud", c).value }); load(); });
        $("#ex", c).onclick = e => act(e.target, async () => dl((await API.get(`/api/expenses/export?month=${$("#em", c).value}`)).file));
        load();
      }],
      ["sheet", "স্প্রেডশিট বিশ্লেষণ", el => {
        const f = html(`<form class="card glass"><h3>Excel / CSV বিশ্লেষণ</h3><input type="file" name="file" accept=".xlsx,.xlsm,.csv" required><input name="question" placeholder="প্রশ্ন (ঐচ্ছিক), যেমন: কোন মাসে বিক্রি সবচেয়ে বেশি?" style="margin-top:.6em"><label class="row"><input type="checkbox" name="insights" value="1" checked style="width:auto"> AI অন্তর্দৃষ্টি</label><button class="btn primary">বিশ্লেষণ</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => {
          e.preventDefault(); out.innerHTML = loading();
          try {
            const a = (await API.req("POST", "/api/data/analyze", new FormData(f))).analysis;
            out.innerHTML = `<div class="card glass"><h3>${esc(a.sheet || "Sheet")} · ${a.rows} সারি</h3><div class="table-wrap"><table><thead><tr><th>কলাম</th><th>সংখ্যা</th><th>যোগফল</th><th>গড়</th><th>সর্বনিম্ন</th><th>সর্বোচ্চ</th><th>শীর্ষ মান</th></tr></thead><tbody>${a.columns.map(x => `<tr><td>${esc(x.name)}</td><td>${x.count}</td><td>${x.sum ?? ""}</td><td>${x.mean ?? ""}</td><td>${x.min ?? ""}</td><td>${x.max ?? ""}</td><td>${x.top ? esc(x.top.map(t => `${t[0]} (${t[1]})`).join(", ")) : ""}</td></tr>`).join("")}</tbody></table></div><canvas id="sc" height="220" style="margin-top:.8em"></canvas></div>`;
            const num = a.columns.find(x => x.numeric);
            if (num) { const i = a.header.indexOf(num.name), lab = a.preview.slice(1).map((r, k) => r[0] || String(k + 1)); Charts.bar($("#sc", out), lab, a.preview.slice(1).map(r => parseFloat(String(r[i]).replace(/,/g, "")) || 0)); }
            if (a.ai) out.appendChild(resultBox(a.ai, { title: "AI অন্তর্দৃষ্টি" }));
          } catch (er) { out.innerHTML = `⚠ ${esc(er.message)}`; }
        };
        el.append(f, out);
      }],
    ], sub);
  },
};

/* ======================= COMMUNICATION ======================= */
Views.comms = {
  title: "Communication", icon: "✉",
  render(v, sub) {
    tabbed(v, [
      ["write", "লেখা সহকারী", el => {
        const f = html(`<form class="card glass"><div class="grid c3"><select name="kind"><option value="email">ইমেইল লেখা</option><option value="reply">উত্তর লেখা</option><option value="sms">SMS লেখা</option><option value="summary">বার্তা সারাংশ</option><option value="meeting">মিটিং সারাংশ</option><option value="translate">অনুবাদ</option></select>
          <select name="tone"><option>স্বাভাবিক</option><option>আনুষ্ঠানিক</option><option>বন্ধুত্বপূর্ণ</option><option>সংক্ষিপ্ত</option></select><input name="target" placeholder="অনুবাদের ভাষা (English)"></div>
          <textarea name="text" placeholder="বিষয় বা মূল বার্তা লিখুন…" required></textarea><button class="btn primary">লিখুন</button></form>`);
        const out = html(`<div style="margin-top:.8em"></div>`);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/write", formData(f)); out.innerHTML = ""; out.appendChild(resultBox(r.result, { title: "খসড়া" })); }); };
        el.append(f, out);
      }],
      ["sms", "SMS", async el => {
        const f = html(`<form class="card glass"><h3>SMS পাঠান (Android SMS permission)</h3><div class="grid c2"><input name="number" placeholder="নম্বর" required><input id="cq" placeholder="কন্টাক্ট খুঁজুন…"></div><div class="list" id="cl"></div><textarea name="text" placeholder="বার্তা" required></textarea><button class="btn primary">পাঠান (অনুমোদন সাপেক্ষে)</button></form>`);
        const inbox = html(`<div class="card glass list" style="margin-top:.8em">${loading()}</div>`);
        el.append(f, inbox);
        $("#cq", f).oninput = debounce(async e => { try { const r = await API.get(`/api/contacts?q=${encodeURIComponent(e.target.value)}`); $("#cl", f).innerHTML = r.items.slice(0, 6).map(x => `<div class="item" style="cursor:pointer" data-n="${esc(x.number)}">${esc(x.name)} <span class="small muted">${esc(x.number)}</span></div>`).join(""); $$("[data-n]", f).forEach(i => i.onclick = () => { f.number.value = i.dataset.n; $("#cl", f).innerHTML = ""; }); } catch (er) { toast(er.message, "error"); } }, 400);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/sms/send", formData(f)); if (r.result?.pending_confirmation) { toast("নিশ্চিত করতে নোটিফিকেশন প্যানেলে অনুমোদন দিন"); App.refreshNotifs(); App.openNotifs(); } }); };
        try { const r = await API.get("/api/sms"); inbox.innerHTML = `<h3>সাম্প্রতিক SMS</h3>` + (r.items.map(m => `<div class="item"><div class="grow"><b>${esc(m.number)}</b> <span class="small muted">${esc(m.received || "")}</span><div class="small">${esc(m.body)}</div></div></div>`).join("") || `<div class="empty">কোনো SMS নেই</div>`); }
        catch (er) { inbox.innerHTML = `<div class="empty">⚠ ${esc(er.message)}</div>`; }
      }],
      ["email", "ইমেইল", async el => {
        const f = html(`<form class="card glass"><h3>ইমেইল পাঠান</h3><input name="to" type="email" placeholder="প্রাপক" required><input name="subject" placeholder="বিষয়" required style="margin-top:.5em"><textarea name="body" placeholder="বার্তা" required></textarea><button class="btn primary">পাঠান (অনুমোদন সাপেক্ষে)</button></form>`);
        const inbox = html(`<div class="card glass" style="margin-top:.8em"><div class="row"><input id="eq" class="grow" placeholder="ইনবক্সে খুঁজুন"><button class="btn sm" id="el">ইনবক্স লোড</button></div><div class="list" id="ei"></div></div>`);
        el.append(f, inbox);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/email/send", formData(f)); if (r.result?.pending_confirmation) { toast("অনুমোদন দিন"); App.refreshNotifs(); App.openNotifs(); } }); };
        $("#el", inbox).onclick = e => act(e.target, async () => {
          const r = await API.get(`/api/email?q=${encodeURIComponent($("#eq", inbox).value)}`);
          $("#ei", inbox).innerHTML = r.items.map((m, i) => `<div class="item"><div class="grow"><b>${esc(m.subject)}</b><div class="small muted">${esc(m.from)} · ${esc(m.date)}</div></div><button class="btn sm" data-i="${i}">সারাংশ</button></div>`).join("") || `<div class="empty">কিছু নেই</div>`;
          $$("[data-i]", inbox).forEach(b => b.onclick = () => act(b, async () => { const m = r.items[b.dataset.i]; const s = await API.post("/api/write", { kind: "summary", text: `From: ${m.from}\nSubject: ${m.subject}\n\n${m.body}` }); modal(resultBox(s.result + "\n\n---\n" + m.body.slice(0, 3000), { title: m.subject })); }));
        });
      }],
    ], sub);
  },
};

/* ======================= SECURITY ======================= */
Views.security = {
  title: "Security", icon: "🛡",
  render(v, sub) {
    tabbed(v, [
      ["password", "পাসওয়ার্ড", el => {
        const c = html(`<div class="grid c2"><div class="card glass"><h3>শক্তিশালী পাসওয়ার্ড তৈরি</h3><div class="row"><input id="pl" type="number" value="16" min="8" max="64" style="width:auto"><label class="row" style="margin:0"><input type="checkbox" id="ps" checked style="width:auto"> চিহ্ন</label><button class="btn primary" id="pg">তৈরি</button></div><div class="calc-result" id="po" style="word-break:break-all"></div></div>
          <div class="card glass"><h3>পাসওয়ার্ড কতটা শক্তিশালী?</h3><input id="pc" type="password" placeholder="পাসওয়ার্ড লিখুন (কোথাও সংরক্ষিত হয় না)"><div class="progress" style="margin-top:.6em"><span id="pb" style="width:0"></span></div><div id="pt" class="small"></div></div></div>`);
        el.appendChild(c);
        $("#pg", c).onclick = e => act(e.target, async () => { const r = await API.post("/api/security/password", { length: +$("#pl", c).value, symbols: $("#ps", c).checked }); $("#po", c).textContent = r.password; copyText(r.password); });
        $("#pc", c).oninput = debounce(async e => { if (!e.target.value) return; const r = (await API.post("/api/security/password", { check: e.target.value })).result; $("#pb", c).style.width = r.score + "%"; $("#pt", c).innerHTML = `<b>${esc(r.level)}</b> (${r.entropy_bits} bits)<ul>${r.tips.map(t => `<li>${esc(t)}</li>`).join("")}</ul>`; }, 300);
      }],
      ["link", "লিংক যাচাই", el => {
        const f = html(`<form class="card glass"><h3>সন্দেহজনক লিংক / ফিশিং যাচাই</h3><div class="row"><input name="url" class="grow" placeholder="https://..." required><button class="btn primary">যাচাই</button></div><div id="lo"></div></form>`);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = (await API.post("/api/security/link", formData(f))).result; $("#lo", f).innerHTML = `<h3 style="color:${r.risk_score >= 55 ? "var(--danger)" : r.risk_score >= 25 ? "var(--warn)" : "var(--ok)"}">${esc(r.verdict)} - ঝুঁকি ${r.risk_score}/100</h3><p class="small">${esc(r.host)}</p><ul>${r.reasons.map(x => `<li>${esc(x)}</li>`).join("")}</ul>`; }); };
        el.appendChild(f);
      }],
      ["file", "ফাইল স্ক্যান", el => {
        const f = html(`<form class="card glass"><h3>ফাইল নিরাপত্তা বিশ্লেষণ</h3><p class="small muted">ফাইলের আসল ধরন, দ্বৈত এক্সটেনশন, লুকানো স্ক্রিপ্ট পরীক্ষা করে। VirusTotal key (FREE) থাকলে ৭০+ অ্যান্টিভাইরাসে hash যাচাই হয়।</p><input type="file" name="file" required><button class="btn primary" style="margin-top:.6em">স্ক্যান</button><div id="fo"></div></form>`);
        f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = (await API.req("POST", "/api/security/file", new FormData(f))).result; $("#fo", f).innerHTML = md(`### ${r.verdict} (ঝুঁকি ${r.risk_score}/100)\n- ধরন: ${r.detected_type}\n- SHA256: \`${r.sha256}\`\n${(r.reasons || []).map(x => "- " + x).join("\n")}\n${r.virustotal ? "- VirusTotal: " + (typeof r.virustotal === "object" ? JSON.stringify(r.virustotal) : r.virustotal) : ""}`); }); };
        el.appendChild(f);
      }],
      ["logins", "লগইন ইতিহাস", async el => {
        const r = await API.get("/api/security/logins");
        el.innerHTML = `<div class="card glass list">${r.items.map(l => `<div class="item"><span>${l.success ? "✅" : "⛔"}</span><div class="grow small">${esc(l.username)} · ${esc(l.ip)}<div class="muted ellipsis">${esc(l.agent)}</div></div><span class="small muted">${fmtTime(l.created_at)}</span></div>`).join("") || `<div class="empty">নেই</div>`}</div>`;
      }],
      ["data", "ডেটা নিয়ন্ত্রণ", el => {
        const T = { memories: "মেমোরি", conversations: "কথোপকথন", messages: "বার্তা", tasks: "কাজ", reminders: "রিমাইন্ডার", notes: "নোট", events: "ইভেন্ট", expenses: "খরচ", calc_history: "ক্যালকুলেটর ইতিহাস", notifications: "নোটিফিকেশন", login_events: "লগইন ইতিহাস", automation_logs: "অটোমেশন লগ" };
        const c = html(`<div class="card glass"><h3>ব্যাকআপ</h3><button class="btn primary" id="bk">⬇ সব ডেটার ব্যাকআপ (JSON)</button><h3 style="margin-top:1em">ডেটা মুছুন</h3><div class="row"><select id="wt" style="width:auto">${Object.entries(T).map(([k, l]) => `<option value="${k}">${l}</option>`).join("")}</select><button class="btn danger" id="wp">স্থায়ীভাবে মুছুন</button></div><p class="small muted">সব ডেটা শুধু আপনার ফোনে (data/jarvis.db) থাকে। কোনো সার্ভারে পাঠানো হয় না, শুধু AI প্রশ্ন আপনার বেছে নেওয়া AI provider-এ যায়।</p></div>`);
        el.appendChild(c);
        $("#bk", c).onclick = e => act(e.target, async () => dl((await API.post("/api/security/backup")).file));
        $("#wp", c).onclick = async () => { const t = $("#wt", c).value; if (await confirmBox(`"${T[t]}" এর সব ডেটা স্থায়ীভাবে মুছে যাবে। নিশ্চিত?`, "মুছে ফেলুন")) { await API.post("/api/security/wipe", { table: t, confirm: "DELETE" }).then(() => toast("মুছে ফেলা হয়েছে", "ok")).catch(e => toast(e.message, "error")); } };
      }],
    ], sub);
  },
};

/* ======================= CREATIVE ======================= */
Views.creative = {
  title: "Creative Studio", icon: "✨",
  render(v) {
    v.innerHTML = "";
    const f = html(`<form class="card glass"><h3>সৃজনশীল ও বিশ্লেষণ সহকারী</h3><div class="grid c2"><select name="kind">
      <option value="story">গল্প</option><option value="poem">কবিতা</option><option value="caption">সোশ্যাল মিডিয়া ক্যাপশন</option><option value="music">গান ও সুর</option><option value="youtube">YouTube কনটেন্ট প্ল্যান</option><option value="ideas">আইডিয়া</option><option value="game">গেম ডিজাইন</option><option value="presentation">প্রেজেন্টেশন ডিজাইন</option><option value="animation">অ্যানিমেশন স্টোরিবোর্ড</option>
      <option value="decision">সিদ্ধান্ত বিশ্লেষণ</option><option value="scenario">পরিস্থিতি বিশ্লেষণ</option><option value="science">বিজ্ঞান/প্রকৌশল বিশ্লেষণ</option><option value="compare">প্রযুক্তি/পণ্য তুলনা</option></select>
      <select name="tone"><option>স্বাভাবিক</option><option>মজার</option><option>আবেগময়</option><option>পেশাদার</option><option>শিশুদের জন্য</option></select></div>
      <textarea name="text" placeholder="বিষয়, বিবরণ বা বিকল্পগুলো লিখুন…" required></textarea><div class="row"><button class="btn primary">তৈরি করুন</button><button type="button" class="btn" onclick="App.go('image')">🎨 ছবি তৈরি</button><button type="button" class="btn" onclick="App.go('video','script')">🎬 ভিডিও স্ক্রিপ্ট</button></div></form>`);
    const out = html(`<div style="margin-top:.8em"></div>`);
    f.onsubmit = async e => { e.preventDefault(); await act(e.submitter, async () => { const r = await API.post("/api/write", formData(f)); out.innerHTML = ""; out.appendChild(resultBox(r.result, { title: f.kind.selectedOptions[0].text })); }); };
    v.append(f, out);
  },
};
