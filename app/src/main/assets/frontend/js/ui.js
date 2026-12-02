/* eLu JaRViS - UI helpers (no external libraries, works offline) */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];

function esc(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
}

/* Build DOM from an HTML string */
function html(str) {
  const t = document.createElement("template");
  t.innerHTML = str.trim();
  return t.content.firstElementChild;
}

/* Small, safe Markdown renderer (escapes HTML first) */
function md(src) {
  if (!src) return "";
  const blocks = [];
  let s = String(src).replace(/```([\w+#-]*)\n?([\s\S]*?)```/g, (_, lang, code) => {
    blocks.push(`<pre data-lang="${esc(lang)}"><code>${esc(code.replace(/\n$/, ""))}</code></pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  s = esc(s);
  // tables
  s = s.replace(/((?:^\|.*\|\s*$\n?)+)/gm, tbl => {
    const rows = tbl.trim().split("\n").filter(r => !/^\|\s*:?-{2,}/.test(r));
    if (rows.length < 1) return tbl;
    const cells = r => r.trim().replace(/^\||\|$/g, "").split("|").map(c => c.trim());
    const head = cells(rows[0]).map(c => `<th>${c}</th>`).join("");
    const body = rows.slice(1).map(r => `<tr>${cells(r).map(c => `<td>${c}</td>`).join("")}</tr>`).join("");
    return `<div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>\n`;
  });
  s = s.replace(/^#### (.*)$/gm, "<h4>$1</h4>").replace(/^### (.*)$/gm, "<h3>$1</h3>")
       .replace(/^## (.*)$/gm, "<h3>$1</h3>").replace(/^# (.*)$/gm, "<h2>$1</h2>");
  s = s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/`([^`\n]+)`/g, "<code>$1</code>");
  s = s.replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+|\/api\/[^\s)]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>');
  s = s.replace(/(^|\s)(https?:\/\/[^\s<]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>');
  s = s.replace(/((?:^[ \t]*[-*•] .*(?:\n|$))+)/gm, l => "<ul>" + l.trim().split("\n").map(i => `<li>${i.replace(/^[ \t]*[-*•] /, "")}</li>`).join("") + "</ul>");
  s = s.replace(/((?:^\d+[.)] .*(?:\n|$))+)/gm, l => "<ol>" + l.trim().split("\n").map(i => `<li>${i.replace(/^\d+[.)] /, "")}</li>`).join("") + "</ol>");
  s = s.split(/\n{2,}/).map(p => /^\s*<(h\d|ul|ol|div|pre|table)/.test(p) || p.includes("\u0000") ? p : `<p>${p.replace(/\n/g, "<br>")}</p>`).join("\n");
  s = s.replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[+i]);
  return s;
}

function toast(msg, type = "info", ms = 3500) {
  let text = String(msg ?? "");
  if (text.length > 600) text = text.slice(0, 600) + "…";
  const t = html(`<div class="toast ${type}">${esc(text)}</div>`);
  $("#toasts").appendChild(t);
  setTimeout(() => t.remove(), ms);
}

function modal(content, { onClose } = {}) {
  const m = $("#modal"), c = $("#modalCard");
  c.innerHTML = "";
  if (typeof content === "string") c.innerHTML = content; else c.appendChild(content);
  m.classList.remove("hidden");
  const close = () => { m.classList.add("hidden"); onClose && onClose(); };
  m.onclick = e => { if (e.target === m) close(); };
  $$("[data-close]", c).forEach(b => b.onclick = close);
  return close;
}

function confirmBox(text, okLabel = "হ্যাঁ, করুন") {
  return new Promise(res => {
    const el = html(`<div><h3>নিশ্চিত করুন</h3><p>${esc(text)}</p>
      <div class="row" style="justify-content:flex-end"><button class="btn" data-no>বাতিল</button><button class="btn primary" data-yes>${esc(okLabel)}</button></div></div>`);
    const close = modal(el, { onClose: () => res(false) });
    $("[data-no]", el).onclick = () => { close(); res(false); };
    $("[data-yes]", el).onclick = () => { res(true); $("#modal").classList.add("hidden"); };
  });
}

function loading(text = "প্রসেস হচ্ছে…") {
  return `<div class="loading-box"><span class="spinner"></span>${esc(text)}</div>`;
}

function fmtTime(ts) {
  if (!ts) return "";
  const d = new Date(ts * 1000);
  return d.toLocaleString("bn-BD", { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
}
function fmtDate(ts) { return ts ? new Date(ts * 1000).toLocaleDateString("bn-BD", { dateStyle: "medium" }) : ""; }
function fmtBytes(b) {
  if (b == null) return "";
  const u = ["B", "KB", "MB", "GB", "TB"]; let i = 0;
  while (b >= 1024 && i < u.length - 1) { b /= 1024; i++; }
  return `${b.toFixed(i ? 1 : 0)} ${u[i]}`;
}
function fileToDataURL(file) {
  return new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
}
function debounce(fn, ms = 300) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
function copyText(t) { navigator.clipboard?.writeText(t).then(() => toast("কপি হয়েছে", "ok")).catch(() => toast("কপি করা যায়নি", "error")); }

/* Render a form into an object */
function formData(form) { return Object.fromEntries(new FormData(form).entries()); }

/* Show a result area with markdown + copy/speak/download buttons */
function resultBox(text, { title = "", file = null } = {}) {
  const el = html(`<div class="card glass"><div class="row between"><h3>${esc(title)}</h3>
    <div class="row"><button class="btn sm" data-copy>কপি</button><button class="btn sm" data-speak>🔊</button>
    ${file ? `<a class="btn sm" href="${esc(file)}?dl=1">ডাউনলোড</a>` : ""}</div></div><div class="md">${md(text)}</div></div>`);
  $("[data-copy]", el).onclick = () => copyText(text);
  $("[data-speak]", el).onclick = () => Voice.speak(text);
  return el;
}
