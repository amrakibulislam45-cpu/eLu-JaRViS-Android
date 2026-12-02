/* eLu JaRViS - tiny canvas chart library (bar, line, pie/donut). Offline, no dependencies. */
const Charts = (() => {
  const palette = ["#00e5ff", "#2f7bff", "#26e39a", "#ffc247", "#ff4d6d", "#b388ff", "#ff8a3d", "#4dd0e1", "#9ccc65", "#f06292"];
  function setup(canvas, h = 220) {
    const dpr = window.devicePixelRatio || 1, w = canvas.clientWidth || 300;
    canvas.width = w * dpr; canvas.height = h * dpr; canvas.style.height = h + "px";
    const ctx = canvas.getContext("2d"); ctx.scale(dpr, dpr);
    const css = getComputedStyle(document.body);
    return { ctx, w, h, text: css.getPropertyValue("--muted").trim() || "#7fa3c0", grid: css.getPropertyValue("--border").trim() };
  }
  function bar(canvas, labels, values, { h = 220, color } = {}) {
    const { ctx, w, text, grid } = setup(canvas, h);
    const max = Math.max(1, ...values), pad = 30, bw = (w - pad - 10) / Math.max(1, values.length);
    ctx.font = "11px sans-serif"; ctx.fillStyle = text; ctx.strokeStyle = grid;
    for (let i = 0; i <= 4; i++) { const y = 10 + (h - 40) * i / 4; ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(w, y); ctx.stroke(); ctx.fillText(Math.round(max * (1 - i / 4)), 0, y + 4); }
    values.forEach((v, i) => {
      const bh = (h - 40) * v / max, x = pad + i * bw + bw * .15, y = h - 30 - bh;
      const g = ctx.createLinearGradient(0, y, 0, h - 30); g.addColorStop(0, color || palette[0]); g.addColorStop(1, palette[1]);
      ctx.fillStyle = g; ctx.fillRect(x, y, bw * .7, bh);
      ctx.fillStyle = text; ctx.save(); ctx.translate(x + bw * .35, h - 16); ctx.textAlign = "center";
      ctx.fillText(String(labels[i]).slice(0, 8), 0, 0); ctx.restore();
    });
  }
  function line(canvas, labels, values, { h = 220 } = {}) {
    const { ctx, w, text, grid } = setup(canvas, h);
    const max = Math.max(1, ...values), min = Math.min(0, ...values), pad = 30, n = Math.max(2, values.length);
    const X = i => pad + (w - pad - 10) * i / (n - 1), Y = v => 10 + (h - 40) * (1 - (v - min) / (max - min || 1));
    ctx.strokeStyle = grid; ctx.fillStyle = text; ctx.font = "11px sans-serif";
    for (let i = 0; i <= 4; i++) { const y = 10 + (h - 40) * i / 4; ctx.beginPath(); ctx.moveTo(pad, y); ctx.lineTo(w, y); ctx.stroke(); }
    ctx.beginPath(); values.forEach((v, i) => i ? ctx.lineTo(X(i), Y(v)) : ctx.moveTo(X(i), Y(v)));
    ctx.strokeStyle = palette[0]; ctx.lineWidth = 2.5; ctx.shadowColor = palette[0]; ctx.shadowBlur = 8; ctx.stroke(); ctx.shadowBlur = 0;
    labels.forEach((l, i) => { if (labels.length < 15 || i % Math.ceil(labels.length / 10) === 0) ctx.fillText(String(l).slice(0, 6), X(i) - 8, h - 12); });
  }
  function pie(canvas, labels, values, { h = 220, donut = true } = {}) {
    const { ctx, w, text } = setup(canvas, h);
    const total = values.reduce((a, b) => a + b, 0) || 1, r = Math.min(h / 2 - 10, w / 4), cx = r + 10, cy = h / 2;
    let a = -Math.PI / 2;
    values.forEach((v, i) => {
      const s = v / total * Math.PI * 2;
      ctx.beginPath(); ctx.moveTo(cx, cy); ctx.arc(cx, cy, r, a, a + s); ctx.fillStyle = palette[i % palette.length]; ctx.fill(); a += s;
    });
    if (donut) { ctx.globalCompositeOperation = "destination-out"; ctx.beginPath(); ctx.arc(cx, cy, r * .55, 0, Math.PI * 2); ctx.fill(); ctx.globalCompositeOperation = "source-over"; }
    ctx.font = "12px sans-serif";
    labels.slice(0, 10).forEach((l, i) => {
      const y = 16 + i * 20; ctx.fillStyle = palette[i % palette.length]; ctx.fillRect(cx + r + 20, y - 9, 11, 11);
      ctx.fillStyle = text; ctx.fillText(`${String(l).slice(0, 14)} ${Math.round(values[i] / total * 100)}%`, cx + r + 36, y);
    });
  }
  return { bar, line, pie, palette };
})();
