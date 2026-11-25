// Utilidades compartidas por todas las plantillas web (deterministas: nada de Math.random ni Date).
const U = {
  clamp: (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)),
  lerp: (a, b, k) => a + (b - a) * k,
  inOut: k => (k = U.clamp(k), k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2),
  out: k => 1 - Math.pow(1 - U.clamp(k), 3),
  expo: k => (k = U.clamp(k), k === 1 ? 1 : 1 - Math.pow(2, -10 * k)),
  back: k => { k = U.clamp(k); const c = 1.70158; return 1 + (c + 1) * Math.pow(k - 1, 3) + c * Math.pow(k - 1, 2); },
  rand: seed => { let s = seed >>> 0 || 1; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); },
  // beat activo en t, con tiempo local y progreso
  beat(t) {
    const B = SPEC.beats; let i = 0;
    while (i + 1 < B.length && t >= B[i + 1].t0) i++;
    const b = B[i] || { t0: 0, t1: SPEC.total };
    return { i, b, local: t - b.t0, dur: Math.max(0.1, b.t1 - b.t0), k: U.clamp((t - b.t0) / Math.max(0.1, b.t1 - b.t0)) };
  },
  // estado acumulado: cada beat hereda lo que no cambia del anterior
  merged(i) {
    const st = {}; const since = {};
    for (let j = 0; j <= i; j++) {
      const bj = SPEC.beats[j];
      // un título nuevo = tema nuevo: no arrastrar lo anterior
      const nuevo = j > 0 && bj.titulo && bj.titulo !== st.titulo;
      if (nuevo) for (const k of Object.keys(st)) delete st[k];
      delete st.resaltar;  // resaltar solo vale para su frase
      for (const [k, v] of Object.entries(bj)) {
      if (k === 't0' || k === 't1' || k === 'texto') continue;
      if (nuevo || JSON.stringify(st[k]) !== JSON.stringify(v)) since[k] = bj.t0;
      st[k] = v;
    } }
    return { st, since };
  },
  fmt(v, dec = 0) { return Number(v).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec }); },
  rr(ctx, x, y, w, h, r) { ctx.beginPath(); ctx.roundRect(x, y, w, h, r); },
  wrap(ctx, text, maxW) {
    const words = String(text).split(/\s+/); const lines = []; let cur = '';
    for (const w of words) { const s = cur ? cur + ' ' + w : w; if (ctx.measureText(s).width > maxW && cur) { lines.push(cur); cur = w; } else cur = s; }
    if (cur) lines.push(cur); return lines;
  },
};
function makeCanvas() {
  const c = document.createElement('canvas'); c.width = SPEC.w; c.height = SPEC.h;
  c.style.width = SPEC.w + 'px'; c.style.height = SPEC.h + 'px'; document.body.appendChild(c);
  return c.getContext('2d');
}
window.ready = (async () => { await new Promise(r => (document.readyState === 'loading' ? addEventListener('DOMContentLoaded', r) : r()));
  await Promise.all(['Montserrat', 'MontserratXB', 'MontserratBlack', 'Anton', 'Hand'].map(f => document.fonts.load(`40px ${f}`).catch(() => 0)));
  await document.fonts.ready; if (window.setup) await window.setup(); return true; })();
