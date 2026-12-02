/* eLu JaRViS - API client with error handling & offline detection */
const API = {
  async req(method, url, data, { raw = false, timeout = 180000 } = {}) {
    const opt = { method, credentials: "same-origin", headers: {} };
    if (data instanceof FormData) opt.body = data;
    else if (data !== undefined) { opt.headers["Content-Type"] = "application/json"; opt.body = JSON.stringify(data); }
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), timeout);
    opt.signal = ctrl.signal;
    let res;
    try {
      res = await fetch(url, opt);
    } catch (e) {
      clearTimeout(timer);
      throw new Error(e.name === "AbortError" ? "সার্ভার সময়মতো উত্তর দেয়নি" : "লোকাল AI ইঞ্জিনে সংযোগ নেই। অ্যাপটি বন্ধ করে আবার খুলুন।");
    }
    clearTimeout(timer);
    if (raw) return res;
    let json;
    try { json = await res.json(); } catch { throw new Error(`সার্ভার error (${res.status})`); }
    if (res.status === 401 && json.error === "auth_required") { App.showAuth(); throw new Error("আবার লগইন করুন"); }
    if (!json.ok) throw new Error(json.error || "অজানা সমস্যা");
    return json;
  },
  get(u, o) { return this.req("GET", u, undefined, o); },
  post(u, d, o) { return this.req("POST", u, d ?? {}, o); },
  put(u, d) { return this.req("PUT", u, d ?? {}); },
  patch(u, d) { return this.req("PATCH", u, d ?? {}); },
  del(u) { return this.req("DELETE", u); },
  upload(u, fields) {
    const fd = new FormData();
    for (const [k, v] of Object.entries(fields)) if (v !== undefined && v !== null) fd.append(k, v);
    return this.req("POST", u, fd);
  },
};

/* Run an async action with a button spinner + toast on error */
async function act(btn, fn) {
  const label = btn ? btn.innerHTML : null;
  if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner" style="width:16px;height:16px;border-width:2px"></span>'; }
  try { return await fn(); }
  catch (e) { toast(e.message, "error", 6000); }
  finally { if (btn) { btn.disabled = false; btn.innerHTML = label; } }
}
