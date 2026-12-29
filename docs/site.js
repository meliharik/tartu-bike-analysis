// Shared pieces of the four pages: number formats, tooltip, charts, maps and the long exposure in the hero.
// No libraries. Every chart redraws itself when its container changes width.

const NS = 'http://www.w3.org/2000/svg';
export const COLOR = { oslo: '#2d69de', bergen: '#1daa8d', trondheim: '#db2c2f', helsinki: '#c69612', tartu: '#ededeb' };
export const NAME = { oslo: 'Oslo', bergen: 'Bergen', trondheim: 'Trondheim', helsinki: 'Helsinki', tartu: 'Tartu' };
export const INK = '#f3f3f1', QUIET = '#8f8f8c', GREY = '#6f6f6c';
export const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;

export const $ = (q, r = document) => r.querySelector(q);
export const $$ = (q, r = document) => [...r.querySelectorAll(q)];
export const num = (v, d = 0) => Number(v).toLocaleString('en', { minimumFractionDigits: d, maximumFractionDigits: d });
const sign = (v, d) => { v = +Number(v).toFixed(d); return v > 0 ? '+' : v < 0 ? '\u2212' : ''; };
export const pct = (v, d = 0) => sign(v, d) + num(Math.abs(v), d) + '%';
export const signed = (v, d = 0) => sign(v, d) + num(Math.abs(v), d);
export const clock = h => String(Math.floor(((h % 24) + 24) % 24)).padStart(2, '0') + ':' + String(Math.round((h % 1) * 60)).padStart(2, '0');
export const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
export const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
const esc = t => String(t).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
export { esc };

export function h(tag, at = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(at)) {
    if (v == null || v === false) continue;
    if (k === 'style') e.style.cssText = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'html') e.innerHTML = v;
    else e.setAttribute(k, v === true ? '' : v);
  }
  e.append(...kids.flat().filter(k => k != null));
  return e;
}
export function s(tag, at = {}, ...kids) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(at)) if (v != null) e.setAttribute(k, v);
  e.append(...kids.flat());
  return e;
}
const text = (x, y, t, at = {}) => { const e = s('text', { x, y, ...at }); e.textContent = t; return e; };

const cache = new Map();
const MARK = new URL(import.meta.url).search; // the same mark as on this file, see build.py
export const load = name => {
  if (!cache.has(name)) cache.set(name, fetch('data/' + name + MARK).then(r => { if (!r.ok) throw new Error(name + ' ' + r.status); return r.json(); }));
  return cache.get(name);
};
export function whenNear(node, run, margin = '600px') {
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) { io.disconnect(); run(); } }, { rootMargin: margin });
  io.observe(node);
}

// ---------- tooltip
const tipBox = h('div', { class: 'tip', role: 'status' });
document.body.append(tipBox);
export function tip(html, x, y) {
  tipBox.innerHTML = html;
  tipBox.classList.add('on');
  const r = tipBox.getBoundingClientRect(), W = innerWidth;
  let l = x + 16, t = y - r.height - 12;
  if (l + r.width > W - 8) l = x - r.width - 16;
  if (l < 8) l = 8;
  if (t < 8) t = y + 18;
  tipBox.style.left = l + 'px';
  tipBox.style.top = t + 'px';
}
export const untip = () => tipBox.classList.remove('on');
addEventListener('scroll', untip, { passive: true });

// ---------- scales
export const lin = (a, b, c, d) => v => c + (v - a) / (b - a || 1) * (d - c);
export function ticks(a, b, n = 5) {
  const span = b - a, raw = span / n, p = 10 ** Math.floor(Math.log10(raw)), m = raw / p;
  const st = (m < 1.5 ? 1 : m < 3 ? 2 : m < 7 ? 5 : 10) * p, out = [];
  for (let v = Math.ceil(a / st - 1e-9) * st; v <= b + st * 1e-6; v += st) out.push(Math.abs(v) < st * 1e-9 ? 0 : +v.toPrecision(12));
  return out;
}

// ---------- frame: an svg that follows the width of its container
export function frame(host, height, paint, label) {
  const svg = s('svg', { role: 'img', 'aria-label': label || host.closest('figure')?.querySelector('h3')?.textContent || 'Chart' });
  host.replaceChildren(svg);
  let last = 0;
  const go = () => {
    const w = Math.round(host.clientWidth);
    if (!w || w === last) return;
    last = w;
    const H = typeof height === 'function' ? height(w) : height;
    svg.setAttribute('viewBox', `0 0 ${w} ${H}`);
    svg.setAttribute('height', H);
    svg.replaceChildren();
    paint(svg, w, H);
  };
  host._ro?.disconnect();
  host._ro = new ResizeObserver(() => requestAnimationFrame(go));
  host._ro.observe(host);
  go();
  return svg;
}
function axes(g, W, H, m, x, y, o) {
  for (const v of o.y.ticks) {
    g.append(s('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: v === (o.y.base ?? 0) ? 'base' : 'grid' }));
    g.append(text(m.l - 9, y(v) + 4.5, o.y.fmt(v), { 'text-anchor': 'end' }));
  }
  let lastR = -99;
  for (const v of o.x.ticks) {
    const lab = o.x.fmt(v), px = x(v), half = lab.length * 3.6;
    if (px - half < lastR + 8) continue;
    lastR = px + half;
    g.append(text(Math.min(Math.max(px, m.l + (o.x.tight ? half : 0)), W - (o.x.tight ? half : 0)), H - m.b + 21, lab, { 'text-anchor': 'middle' }));
  }
  if (o.y.label) g.append(text(m.l - 9 < 40 ? 0 : 0, m.t - 12, o.y.label, {}));
  if (o.x.label) g.append(text(W - m.r, H - 2, o.x.label, { 'text-anchor': 'end' }));
}
export function legend(host, items) {
  host.before(h('ul', { class: 'legend' }, items.map(([name, color, kind]) => h('li', { style: `--c:${color}` }, h('i', { class: kind || '' }), name))));
}

// ---------- lines with optional bands, one shared cross hair
export function lines(host, o) {
  const m = { l: 46, r: o.direct === false ? 12 : (o.right ?? 96), t: o.y.label ? 30 : 14, b: o.x.label ? 46 : 30, ...o.m };
  if (o.legend !== false && o.series.filter(q => q.name).length > 1) legend(host, o.series.filter(q => q.name).map(q => [q.name, q.color, q.dash ? 'dash' : '']));
  const hosts = host;
  frame(host, o.h || (w => Math.max(260, Math.min(400, w * .52))), (svg, W, H) => {
    if (W < 520) { m.r = o.direct === false ? 10 : 14; }
    const x = lin(o.x.dom[0], o.x.dom[1], m.l, W - m.r), y = lin(o.y.dom[0], o.y.dom[1], H - m.b, m.t);
    for (const b of o.shade || []) {
      svg.append(s('rect', { x: x(b.from), y: m.t, width: x(b.to) - x(b.from), height: H - m.b - m.t, fill: '#141413' }));
      if (b.label) svg.append(text(x(b.from) + 8, m.t + 17, b.label, {}));
    }
    axes(svg, W, H, m, x, y, o);
    const path = (xs, ys) => { let d = '', pen = false; xs.forEach((v, i) => { if (ys[i] == null) { pen = false; return; } d += (pen ? 'L' : 'M') + x(v).toFixed(1) + ' ' + y(ys[i]).toFixed(1); pen = true; }); return d; };
    for (const q of o.series) if (q.lo) {
      let d = ''; q.x.forEach((v, i) => d += (i ? 'L' : 'M') + x(v).toFixed(1) + ' ' + y(Math.min(o.y.dom[1], q.hi[i])).toFixed(1));
      for (let i = q.x.length - 1; i >= 0; i--) d += 'L' + x(q.x[i]).toFixed(1) + ' ' + y(Math.max(o.y.dom[0], q.lo[i])).toFixed(1);
      svg.append(s('path', { d: d + 'Z', fill: q.color, 'fill-opacity': .2 }));
    }
    for (const k of o.marks || []) {
      svg.append(s('line', { x1: x(k.x), x2: x(k.x), y1: m.t, y2: H - m.b, stroke: '#5a5a58', 'stroke-dasharray': '2 4' }));
      svg.append(text(x(k.x) + (k.left ? -7 : 7), m.t + (k.dy || 12), k.label, { class: 'on', 'text-anchor': k.left ? 'end' : 'start' }));
    }
    const ends = [];
    for (const q of o.series) {
      svg.append(s('path', { d: path(q.x, q.y), fill: 'none', stroke: q.color, 'stroke-width': q.width || 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', 'stroke-dasharray': q.dash ? '3 5' : null }));
      if (q.dots) q.x.forEach((v, i) => q.y[i] != null && svg.append(s('circle', { cx: x(v), cy: y(q.y[i]), r: 4, fill: q.color, stroke: '#000', 'stroke-width': 2 })));
      const i = q.y.findLastIndex(v => v != null);
      if (o.direct !== false && q.name && W >= 520) ends.push({ x: x(q.x[i]), y: y(q.y[i]), t: q.end || q.name });
    }
    ends.sort((a, b) => a.y - b.y);
    for (let i = 1; i < ends.length; i++) if (ends[i].y - ends[i - 1].y < 17 && Math.abs(ends[i].x - ends[i - 1].x) < 80) ends[i].y = ends[i - 1].y + 17;
    const far = Math.max(...ends.map(e => e.x));
    for (const e of ends) svg.append(text((far - e.x < 80 ? far : e.x) + 10, e.y + 4.5, e.t, { class: 'on' }));
    // cross hair
    const xs = [...new Set(o.series.flatMap(q => q.x))].sort((a, b) => a - b);
    const hair = s('line', { y1: m.t, y2: H - m.b, stroke: '#8f8f8c', visibility: 'hidden' }), dots = o.series.map(q => s('circle', { r: 5, fill: q.color, stroke: '#000', 'stroke-width': 2, visibility: 'hidden' }));
    svg.append(hair, ...dots);
    const show = (k, cx, cy) => {
      const v = xs[k];
      hair.setAttribute('x1', x(v)); hair.setAttribute('x2', x(v)); hair.setAttribute('visibility', 'visible');
      let t = `<b>${esc((o.x.tip || o.x.fmt)(v))}</b>`;
      o.series.forEach((q, j) => {
        const i = q.x.indexOf(v), ok = i >= 0 && q.y[i] != null;
        dots[j].setAttribute('visibility', ok ? 'visible' : 'hidden');
        if (!ok) return;
        dots[j].setAttribute('cx', x(v)); dots[j].setAttribute('cy', y(q.y[i]));
        t += `<br><i style="--c:${q.color}"></i>${q.name ? esc(q.name) + ' ' : ''}<b>${(o.y.tip || o.y.fmt)(q.y[i])}</b>${q.lo ? ` (${(o.y.tip || o.y.fmt)(q.lo[i])} to ${(o.y.tip || o.y.fmt)(q.hi[i])})` : ''}`;
      });
      const r = svg.getBoundingClientRect();
      tip(t, cx ?? r.left + x(v), cy ?? r.top + m.t + 30);
    };
    const off = () => { hair.setAttribute('visibility', 'hidden'); dots.forEach(d => d.setAttribute('visibility', 'hidden')); untip(); };
    let at = 0;
    svg.onpointermove = e => { const r = svg.getBoundingClientRect(), px = e.clientX - r.left; at = 0; xs.forEach((v, i) => { if (Math.abs(x(v) - px) < Math.abs(x(xs[at]) - px)) at = i; }); show(at, e.clientX, e.clientY); };
    svg.onpointerleave = off;
    svg.setAttribute('tabindex', 0);
    svg.onkeydown = e => { const d = { ArrowRight: 1, ArrowLeft: -1 }[e.key]; if (d) { e.preventDefault(); at = Math.max(0, Math.min(xs.length - 1, at + d)); show(at); } if (e.key === 'Escape') off(); };
    svg.onfocus = () => { if (svg.matches(':focus-visible')) show(at); };
    svg.onblur = off;
  }, o.aria);
  if (o.table !== false) numbers(hosts, () => {
    const xs = [...new Set(o.series.flatMap(q => q.x))].sort((a, b) => a - b), named = o.series.filter(q => q.name || o.series.length === 1);
    return { head: [o.x.name || '', ...named.map(q => q.name || o.y.name || 'Value')], rows: xs.map(v => [(o.x.tip || o.x.fmt)(v), ...named.map(q => { const i = q.x.indexOf(v); return i < 0 || q.y[i] == null ? '' : (o.y.tip || o.y.fmt)(q.y[i]); })]) };
  });
}

// ---------- what a model trained in other cities is worth, by days of local history
export function borrowing(host, T) {
  const H = T.histories, x = H.map(q => q.days), g = k => H.map(q => { const v = q.models[k].r2 * 100; return v < 0 ? null : v; });
  const S = [{ name: 'Usual level', color: QUIET, dash: true, y: g('usual level') }, { name: 'Trained in Tartu', color: COLOR.tartu, dots: true, y: g('local, two graphs') }, { name: 'Trained elsewhere', color: '#b08cff', width: 2.8, dots: true, y: g('borrowed, two graphs') }, { name: 'Elsewhere, then tuned', color: '#6e5a9e', dots: true, y: g('tuned, two graphs') }].map(q => ({ ...q, x }));
  const v = S.flatMap(q => q.y).filter(q => q != null), lo = Math.floor(Math.min(...v) / 10) * 10, hi = Math.ceil(Math.max(...v) / 10) * 10, t = [];
  for (let i = lo; i <= hi; i += 10) t.push(i);
  lines(host, { right: 156, series: S, x: { dom: [0, Math.max(...x) + 1], ticks: x.filter(d => d !== 2), fmt: String, tip: d => `${d} ${d === 1 ? 'day' : 'days'} of history`, label: 'Days of history in Tartu' }, y: { dom: [lo, hi], ticks: t, fmt: q => q + '%', tip: q => num(q, 1) + '%', base: lo } });
}

// ---------- a link to a section lands on it, also when charts that come later push it down
export function settle() {
  const t = location.hash.length > 1 && document.getElementById(decodeURIComponent(location.hash.slice(1)));
  if (!t) return;
  const go = () => t.scrollIntoView({ behavior: 'instant' }), ro = new ResizeObserver(go), stop = () => ro.disconnect();
  go();
  ro.observe(document.body);
  for (const e of ['wheel', 'touchstart', 'keydown', 'pointerdown']) addEventListener(e, stop, { once: true, passive: true });
  setTimeout(stop, 3000);
}

// ---------- the numbers behind a chart, on demand
export function numbers(host, make) {
  const fig = host.closest('figure');
  if (!fig || fig.querySelector('details.numbers')) return;
  const d = h('details', { class: 'more numbers' }, h('summary', {}, 'Numbers'));
  d.addEventListener('toggle', () => {
    if (!d.open || d.children.length > 1) return;
    const t = make();
    d.append(h('div', { class: 'scroll', tabindex: 0 }, h('table', {}, h('thead', {}, h('tr', {}, t.head.map((c, i) => h('th', { class: i ? 'n' : '' }, String(c))))), h('tbody', {}, t.rows.map(r => h('tr', {}, r.map((c, i) => h('td', { class: i ? 'n' : '' }, String(c)))))))));
  });
  fig.append(d);
}

// ---------- horizontal bars as a real table
export function barRows(host, rows, o = {}) {
  const lo = o.min ?? Math.min(0, ...rows.map(r => r.lo ?? r.v)), hi = o.max ?? Math.max(0, ...rows.map(r => r.hi ?? r.v)), p = v => (Math.max(lo, Math.min(hi, v)) - lo) / (hi - lo) * 100, f = o.fmt || (v => num(v));
  const t = h('table', { class: 'rows', style: `--name:${o.name || '34%'};--val:${o.val || '74px'}` }, h('tbody', {}, rows.map(r => {
    const a = p(Math.min(0, r.v)), b = p(Math.max(0, r.v));
    const track = h('div', { class: 'track' }, h('div', { class: 'fill' + (r.v < 0 ? ' neg' : ''), style: `left:${a}%;width:${Math.max(.3, b - a)}%;--c:${r.color || o.color || INK}` }));
    if (lo < 0) track.append(h('div', { class: 'zero', style: `left:${p(0)}%` }));
    if (r.lo != null) track.append(h('div', { class: 'band', style: `left:${p(r.lo)}%;width:${p(r.hi) - p(r.lo)}%` }));
    const row = h('tr', { class: r.hot ? 'hot' : '' }, h('td', {}, r.name, r.note ? h('small', {}, r.note) : null), h('td', {}, track), h('td', { class: 'v' }, f(r.v)));
    const say = r.tip || (r.lo != null ? `<b>${esc(r.name)}</b><br>${f(r.v)}, likely between ${f(r.lo)} and ${f(r.hi)}` : `<b>${esc(r.name)}</b><br>${f(r.v)}`);
    row.onpointermove = e => tip(say, e.clientX, e.clientY);
    row.onpointerleave = untip;
    return row;
  })));
  host.replaceChildren(t);
}

// ---------- one bar per row, cut into parts that add up to a hundred
export function partRows(host, rows, keys, o = {}) {
  const tone = (k, c) => k.color ? `--c:${k.color}` : `--c:${c};opacity:${k.shade}`;
  host.before(h('ul', { class: 'legend' }, keys.map(k => h('li', { style: `--c:${k.key || k.color || INK}` }, h('i', { class: k.open ? 'ring' : 'dot', style: `opacity:${k.color ? 1 : k.shade}` }), k.name))));
  host.append(h('table', { class: 'rows', style: `--name:${o.name || '120px'};--val:${o.val || '64px'}` }, h('tbody', {}, rows.map(r => {
    let at = 0;
    const bits = r.parts.map((v, i) => { const a = at; at += v; return v > 0 ? h('div', { class: keys[i].open ? 'fill open' : 'fill', style: `${i ? `left:calc(${a}% + 2px);width:calc(${v}% - 2px)` : `left:0;width:${v}%;border-radius:0`};${tone(keys[i], r.color)}` }) : null; });
    const row = h('tr', {}, h('td', {}, r.name), h('td', {}, h('div', { class: 'track' }, bits)), h('td', { class: 'v' }, r.say));
    row.onpointermove = e => tip(`<b>${esc(r.name)}</b>` + keys.map((k, i) => `<br>${esc(k.name)} ${num(r.parts[i])}%`).join(''), e.clientX, e.clientY);
    row.onpointerleave = untip;
    return row;
  }))));
  numbers(host, () => ({ head: ['', ...keys.map(k => k.name)], rows: rows.map(r => [r.name, ...r.parts.map(v => num(v, 1) + '%')]) }));
}
export const explained = (host, rows) => partRows(host, rows.map(([name, e, color]) => { const a = e.calendar * 100, b = e.calendar_and_weather * 100; return { name, color, parts: [a, b - a, 100 - b], say: num(b) + '%' }; }), [{ name: 'Weekday and holidays', shade: 1 }, { name: 'Weather', shade: .55 }, { name: 'Unknown', color: '#242423', key: '#4a4a48' }]);

// ---------- several dots on one rail per row
export function dotRows(host, rows, o) {
  const p = v => (v - o.min) / (o.max - o.min) * 100, f = o.fmt;
  if (o.keys?.length > 1) legend(host, o.keys.map(k => [k.name, k.color, k.ring ? 'ring' : 'dot']));
  host.replaceChildren(h('table', { class: 'rows', style: `--name:${o.name || '34%'};--val:0px` }, h('tbody', {}, rows.map(r => {
    const track = h('div', { class: 'track' }, h('div', { class: 'rail' }), o.min < 0 && o.max >= 0 ? h('div', { class: 'zero', style: `left:${p(0)}%` }) : null);
    const vs = r.vs.map((v, i) => [v, i]).filter(q => q[0] != null);
    for (const [v, i] of vs) track.append(h('div', { class: 'dot' + (o.keys[i].ring ? ' ring' : ''), style: `left:${p(v)}%;--c:${o.keys[i].color}` }));
    const row = h('tr', {}, h('td', {}, r.name, r.note ? h('small', {}, r.note) : null), h('td', { colspan: 2 }, track));
    row.onpointermove = e => tip(`<b>${esc(r.name)}</b>` + vs.map(([v, i]) => `<br><i style="--c:${o.keys[i].color}"></i>${esc(o.keys[i].name)} <b>${f(v)}</b>`).join(''), e.clientX, e.clientY);
    row.onpointerleave = untip;
    return row;
  }))));
  const ax = h('div', { class: 'axis', style: `--name:${o.name || '34%'}` }, h('span'), h('div', { style: 'position:relative;height:22px' }, o.ticks.map(v => h('span', { style: `position:absolute;left:${p(v)}%;transform:translateX(-50%);white-space:nowrap` }, f(v)))));
  host.append(ax);
  numbers(host, () => ({ head: ['', ...o.keys.map(k => k.name)], rows: rows.map(r => [r.name, ...r.vs.map(v => v == null ? '' : f(v))]) }));
}

// ---------- vertical columns, optionally with a reference line
export function columns(host, o) {
  const m = { l: o.y.hide ? 0 : 42, r: 6, t: o.top ?? 14, b: 28, ...o.m };
  frame(host, o.h || 260, (svg, W, H) => {
    const n = o.v.length, x = lin(0, n, m.l, W - m.r), y = lin(0, o.y.max, H - m.b, m.t), bw = (W - m.l - m.r) / n;
    if (!o.y.hide) for (const v of o.y.ticks) { svg.append(s('line', { x1: m.l, x2: W - m.r, y1: y(v), y2: y(v), class: v ? 'grid' : 'base' }), text(m.l - 8, y(v) + 4.5, o.y.fmt(v), { 'text-anchor': 'end' })); }
    for (const b of o.shade || []) svg.append(s('rect', { x: x(b.from), y: m.t, width: x(b.to) - x(b.from), height: H - m.b - m.t, fill: '#1b1b1a' }));
    o.v.forEach((v, i) => { const hh = Math.max(v ? 1 : 0, H - m.b - y(Math.min(o.y.max, v))), gap = Math.min(2, bw * .2); if (hh) svg.append(s('path', { d: roundTop(x(i) + gap / 2, H - m.b - hh, Math.max(1, bw - gap), hh, Math.min(4, bw / 3)), fill: o.color(i, v) })); });
    if (o.ref) svg.append(s('path', { d: o.ref.map((v, i) => `${i ? 'L' : 'M'}${x(i + .5).toFixed(1)} ${y(v).toFixed(1)}`).join(''), fill: 'none', stroke: '#b9b9b6', 'stroke-width': 1.5, 'stroke-dasharray': '1 4', 'stroke-linecap': 'round' }));
    for (const [i, t] of o.x) svg.append(text(x(i), H - 7, t, { 'text-anchor': 'middle' }));
    for (const k of o.notes || []) { svg.append(s('line', { x1: x(k.x), x2: x(k.x), y1: k.y ?? m.t, y2: H - m.b, stroke: '#8f8f8c' }), text(x(k.x) + (k.end ? -6 : 6), (k.y ?? m.t) + 10, k.t, { class: 'on', 'text-anchor': k.end ? 'end' : 'start' })); }
    svg.onpointermove = e => { const r = svg.getBoundingClientRect(), i = Math.floor((e.clientX - r.left - m.l) / bw); if (i >= 0 && i < n) tip(o.tip(i), e.clientX, e.clientY); else untip(); };
    svg.onpointerleave = untip;
  }, o.aria);
}
const roundTop = (x, y, w, hh, r) => { r = Math.min(r, hh); return `M${x} ${y + hh}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + w - r}Q${x + w} ${y} ${x + w} ${y + r}V${y + hh}Z`; };

// ---------- scatter with a fitted line
export function scatter(host, o) {
  const m = { l: 46, r: 16, t: o.y.label ? 30 : 14, b: o.x.label ? 46 : 30 };
  frame(host, o.h || (w => Math.max(280, Math.min(440, w * .66))), (svg, W, H) => {
    const x = lin(...o.x.dom, m.l, W - m.r), y = lin(...o.y.dom, H - m.b, m.t), max = Math.max(...o.dots.map(d => d.size || 1));
    axes(svg, W, H, m, x, y, o);
    const cs = o.dots.map(d => { const c = s('circle', { cx: x(d.x), cy: y(Math.max(o.y.dom[0], Math.min(o.y.dom[1], d.y))), r: o.r || 3 + 7 * Math.sqrt((d.size || 1) / max), fill: d.color || o.color, 'fill-opacity': .55, stroke: '#000', 'stroke-width': 1 }); svg.append(c); return c; });
    for (const f of o.fits || (o.fit ? [o.fit] : [])) svg.append(s('line', { x1: x(f.from ?? o.x.dom[0]), x2: x(f.to ?? o.x.dom[1]), y1: y(f.a + f.b * (f.from ?? o.x.dom[0])), y2: y(f.a + f.b * (f.to ?? o.x.dom[1])), stroke: f.color || INK, 'stroke-width': 1.5 }));
    svg.onpointermove = e => {
      const r = svg.getBoundingClientRect(), px = e.clientX - r.left, py = e.clientY - r.top;
      let best = -1, bd = 900;
      o.dots.forEach((d, i) => { const q = (x(d.x) - px) ** 2 + (y(d.y) - py) ** 2; if (q < bd) { bd = q; best = i; } });
      cs.forEach((c, i) => c.setAttribute('fill-opacity', i === best ? 1 : .55));
      best >= 0 ? tip(o.tip(o.dots[best]), e.clientX, e.clientY) : untip();
    };
    svg.onpointerleave = () => { untip(); cs.forEach(c => c.setAttribute('fill-opacity', .55)); };
  }, o.aria);
}

// ---------- hour by weekday grid
export function week(host, matrix, color, unit = 'rides an hour') {
  const max = Math.max(...matrix.flat());
  const kids = [];
  matrix.forEach((r, d) => { kids.push(h('b', {}, DAYS[d].slice(0, 3))); r.forEach((v, hr) => kids.push(h('i', { style: `--c:${color};opacity:${(.06 + .94 * Math.sqrt(v / max)).toFixed(3)}`, 'data-t': `<b>${DAYS[d]} ${clock(hr)}</b><br>${num(v, v < 20 ? 1 : 0)} ${unit}` }))); });
  kids.push(h('b'));
  for (let i = 0; i < 24; i++) kids.push(h('span', {}, i % 6 ? '' : String(i)));
  const g = h('div', { class: 'week', role: 'img', 'aria-label': 'Average rides for every hour of the week' }, kids);
  g.onpointermove = e => { const t = e.target.dataset?.t; t ? tip(t, e.clientX, e.clientY) : untip(); };
  g.onpointerleave = untip;
  host.replaceChildren(g);
  numbers(host, () => ({ head: ['Hour', ...DAYS.map(d => d.slice(0, 3))], rows: [...Array(24).keys()].map(i => [clock(i), ...matrix.map(r => num(r[i], 1))]) }));
}

// ---------- every day of every year as a thin bar
export function calendar(host, daily, color, o = {}) {
  const t0 = Date.parse(daily.start + 'T00:00Z'), day = 864e5, years = new Map();
  daily.trips.forEach((n, i) => { const d = new Date(t0 + i * day), y = d.getUTCFullYear(); if (!years.has(y)) years.set(y, new Array(366).fill(null)); years.get(y)[Math.round((Date.UTC(y, d.getUTCMonth(), d.getUTCDate()) - Date.UTC(y, 0, 1)) / day)] = n; });
  const max = o.max || Math.max(...daily.trips), ys = [...years.keys()], rowH = o.row || 34, gap = 8, left = 44, top = 24;
  const c = h('canvas', { role: 'img', 'aria-label': 'Rides per day, one row per year' });
  host.replaceChildren(c);
  const draw = () => {
    const W = host.clientWidth, H = top + ys.length * (rowH + gap), k = Math.min(2, devicePixelRatio || 1), g = c.getContext('2d');
    c.width = W * k; c.height = H * k; c.style.height = H + 'px';
    g.scale(k, k);
    g.font = '13px "Schibsted Grotesk", sans-serif'; g.fillStyle = QUIET;
    const cw = (W - left) / 366;
    for (let q = 0; q < 12; q++) { const x = left + (Date.UTC(2020, q, 1) - Date.UTC(2020, 0, 1)) / day * cw; if (W > 620 || q % 2 === 0) g.fillText(MONTHS[q].slice(0, 3), x, 12); }
    ys.forEach((y, r) => {
      const Y = top + r * (rowH + gap);
      g.fillStyle = '#b9b9b6'; g.fillText(y, 0, Y + rowH / 2 + 4.5);
      years.get(y).forEach((n, i) => { if (n == null) return; const v = Math.max(0, n) / max; g.globalAlpha = 1; g.fillStyle = '#0e0e0d'; g.fillRect(left + i * cw, Y, Math.max(1, cw * .82), rowH); if (n > 0) { g.globalAlpha = .08 + .92 * Math.min(1, Math.pow(v, .62)); g.fillStyle = color; g.fillRect(left + i * cw, Y, Math.max(1, cw * .82), rowH); } });
      g.globalAlpha = 1;
    });
    c.onpointermove = e => { const b = c.getBoundingClientRect(), i = Math.floor((e.clientX - b.left - left) / cw), r = Math.floor((e.clientY - b.top - top) / (rowH + gap)), y = ys[r], n = years.get(y)?.[i]; if (n == null) return untip(); const d = new Date(Date.UTC(y, 0, 1) + i * day); tip(`<b>${DAYS[(d.getUTCDay() + 6) % 7]} ${d.getUTCDate()} ${MONTHS[d.getUTCMonth()]} ${y}</b><br>${num(n)} rides`, e.clientX, e.clientY); };
    c.onpointerleave = untip;
  };
  new ResizeObserver(() => requestAnimationFrame(draw)).observe(host);
  document.fonts?.ready.then(draw);
}

// ---------- buttons where one is chosen
export function pick(host, items, on, first = 0) {
  const bs = items.map((it, i) => h('button', { type: 'button', 'aria-pressed': String(i === first), style: it.color ? `--c:${it.color}` : null, onclick: () => { bs.forEach((b, j) => b.setAttribute('aria-pressed', i === j)); on(it, i); } }, it.name));
  host.classList.add('pick');
  host.replaceChildren(...bs);
  on(items[first], first);
  return i => bs[i].click();
}

// ---------- geometry
export function decode(str, grid) {
  const v = []; let i = 0;
  while (i < str.length) { let r = 0, sh = 0, b; do { b = str.charCodeAt(i++) - 63; r |= (b & 31) << sh; sh += 5; } while (b >= 32); v.push((r >> 1) ^ -(r & 1)); }
  const out = new Float32Array(v.length); let x = 0, y = 0;
  for (let j = 0; j < v.length; j += 2) { x += v[j]; y += v[j + 1]; out[j] = x * grid; out[j + 1] = -y * grid; }
  return out;
}
export const place = ([la0, lo0]) => { const k = Math.cos(la0 * Math.PI / 180) * 111320; return (la, lo) => [(lo - lo0) * k, -(la - la0) * 110574]; };
export function fit(pts, W, H, pad) {
  let a = Infinity, b = Infinity, c = -Infinity, d = -Infinity;
  for (const [x, y] of pts) { a = Math.min(a, x); b = Math.min(b, y); c = Math.max(c, x); d = Math.max(d, y); }
  const p = { t: 0, r: 0, b: 0, l: 0, ...pad }, k = Math.min((W - p.l - p.r) / (c - a), (H - p.t - p.b) / (d - b));
  const ox = p.l + (W - p.l - p.r - k * (c - a)) / 2 - k * a, oy = p.t + (H - p.t - p.b - k * (d - b)) / 2 - k * b;
  return { k, x: v => ox + k * v, y: v => oy + k * v };
}
export const trace = (line, f) => { let d = ''; for (let i = 0; i < line.length; i += 2) d += (i ? 'L' : 'M') + f.x(line[i]).toFixed(1) + ' ' + f.y(line[i + 1]).toFixed(1); return d; };

// ---------- station map in svg
export function stationMap(host, o) {
  const P = place(o.center), pts = o.stations.map(q => P(q.lat, q.lon));
  const water = (o.water || []).map(w => decode(w, 4));
  let api = {};
  frame(host, o.h || (w => Math.max(340, Math.min(640, w * .74))), (svg, W, H) => {
    const f = fit(o.focus || pts, W, H, { t: 26, r: 26, b: 26, l: 26, ...o.pad });
    const id = 'c' + Math.random().toString(36).slice(2, 8);
    svg.append(s('clipPath', { id }, s('rect', { width: W, height: H })));
    const base = s('g', { 'clip-path': `url(#${id})` }, water.map(w => s('path', { d: trace(w, f), fill: 'none', stroke: '#2f2f2d', 'stroke-width': 1 })));
    const under = s('g', { 'clip-path': `url(#${id})` }), dots = s('g', { 'clip-path': `url(#${id})` }), over = s('g', { 'pointer-events': 'none' });
    svg.append(base, under, dots, over);
    api = { svg, f, W, H, under, dots, over, pts, xy: i => [f.x(pts[i][0]), f.y(pts[i][1])] };
    o.paint(api);
  }, o.aria);
  return () => o.paint(api);
}

// ---------- the long exposure: one real day of rides, drawn with light
export class Exposure {
  constructor(root, o) {
    this.o = { seconds: 78, trail: 5400, ...o };
    this.c = $('canvas', root); this.g = this.c.getContext('2d');
    this.keep = document.createElement('canvas'); this.glow = document.createElement('canvas');
    this.t = 0; this.on = !calm; this.sets = [];
    this.range = $('.scrub input', root); this.clockBox = $('.clock', root); this.btn = $('.play', root); this.marks = $('.scrub', root);
    this.btn.onclick = () => this.toggle();
    this.range.oninput = () => { this.t = +this.range.value; this.hold = true; this.rebuild(); this.paint(); this.hold = false; };
    this.seen = true;
    new IntersectionObserver(e => { this.seen = e[0].isIntersecting; this.last = 0; }).observe(this.c);
    new ResizeObserver(() => requestAnimationFrame(() => this.size())).observe(this.c);
    this.icon();
    requestAnimationFrame(q => this.loop(q));
  }
  toggle() { this.on = !this.on; if (this.on && this.t >= this.span - 60) { this.t = 0; this.rebuild(); } this.last = 0; this.icon(); }
  icon() { this.btn.setAttribute('aria-label', this.on ? 'Pause' : 'Play'); this.btn.innerHTML = this.on ? '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2 1h3.4v12H2zM8.600 1H12v12H8.600z"/></svg>' : '<svg viewBox="0 0 14 14" aria-hidden="true"><path d="M2.500 .8 12.800 7 2.500 13.200z"/></svg>'; }
  show(sets) {
    this.sets = sets.map(q => {
      const raw = q.day.lines.map(l => decode(l, q.day.grid)), T = q.day.trips, rides = [];
      const cum = raw.map(p => { const c = new Float32Array(p.length / 2); for (let i = 1; i < c.length; i++) c[i] = c[i - 1] + Math.hypot(p[2 * i] - p[2 * i - 2], p[2 * i + 1] - p[2 * i - 1]); return c; });
      for (let i = 0; i < T.length; i += 5) if (raw[T[i + 2]].length > 3) rides.push([T[i], T[i] + T[i + 1], T[i + 2]]);
      rides.sort((a, b) => a[0] - b[0]);
      return { ...q, raw, cum, rides, water: (q.water || []).map(w => decode(w, 4)) };
    });
    this.span = Math.max(...sets.map(q => q.day.hours)) * 3600;
    this.start = new Date(sets[0].day.start.replace(' ', 'T') + ':00Z').getTime();
    this.range.max = this.span; this.range.step = 60;
    $$('.mark', this.marks).forEach(m => m.remove());
    for (const m of sets[0].marks || []) this.marks.append(h('div', { class: 'mark' + (m.right ? ' r' : ''), style: `left:${m.t / this.span * 100}%` }, h('span', {}, m.label)));
    const first = +sets[0].day.start.slice(11, 13), open = sets[0].open; // the first look starts in the middle of the morning, later rounds at the beginning
    this.t = calm ? this.span : open == null ? 0 : (open - first + 24) % 24 * 3600;
    this.size(true);
  }
  size(force) {
    const r = this.c.getBoundingClientRect(), k = Math.min(devicePixelRatio || 1, r.width > 1500 ? 1.5 : 2), W = Math.round(r.width * k), H = Math.round(r.height * k);
    if (!W || (!force && W === this.W && H === this.H)) return;
    this.W = W; this.H = H; this.k = k; this.dim = r.width < 900 ? .6 : 1; // the same rides on a small screen lie closer together
    for (const c of [this.c, this.keep, this.glow]) { c.width = W; c.height = H; }
    const boxes = this.o.layout(r.width, r.height, this.sets.length);
    this.sets.forEach((q, i) => {
      const xs = [], ys = [];
      for (const p of q.raw) for (let j = 0; j < p.length; j += 4) { xs.push(p[j]); ys.push(p[j + 1]); }
      const cut = (a, z) => { a.sort((u, v) => u - v); return [a[Math.floor(a.length * z)], a[Math.floor(a.length * (1 - z)) - 1]]; };
      const [x0, x1] = cut(xs, .004), [y0, y1] = cut(ys, .004), b = boxes[i];
      const f = fit([[x0, y0], [x1, y1]], b.w * k, b.h * k, {}), ox = b.x * k, oy = b.y * k;
      q.box = b;
      q.px = q.raw.map(p => { const o = new Float32Array(p.length); for (let j = 0; j < p.length; j += 2) { o[j] = f.x(p[j]) + ox; o[j + 1] = f.y(p[j + 1]) + oy; } return o; });
      q.shore = q.water.map(p => { const o = new Float32Array(p.length); for (let j = 0; j < p.length; j += 2) { o[j] = f.x(p[j]) + ox; o[j + 1] = f.y(p[j + 1]) + oy; } return o; });
    });
    this.rebuild(); this.paint();
  }
  stroke(g, p) { g.beginPath(); g.moveTo(p[0], p[1]); for (let j = 2; j < p.length; j += 2) g.lineTo(p[j], p[j + 1]); g.stroke(); }
  part(g, q, id, a, b) { // piece of a line between two shares of its length
    const p = q.px[id], c = q.cum[id], n = c.length, L = c[n - 1], A = a * L, B = b * L;
    let i = 1; while (i < n - 1 && c[i] < A) i++;
    const at = (d, j) => { const w = (d - c[j - 1]) / (c[j] - c[j - 1] || 1); return [p[2 * j - 2] + w * (p[2 * j] - p[2 * j - 2]), p[2 * j - 1] + w * (p[2 * j + 1] - p[2 * j - 1])]; };
    let e = at(A, i); g.beginPath(); g.moveTo(e[0], e[1]);
    while (i < n - 1 && c[i] < B) { g.lineTo(p[2 * i], p[2 * i + 1]); i++; }
    e = at(B, i); g.lineTo(e[0], e[1]); g.stroke(); return e;
  }
  layerSetup(g, q, alpha, w) { g.globalCompositeOperation = 'lighter'; g.strokeStyle = q.color; g.globalAlpha = alpha; g.lineWidth = w * this.k; g.lineJoin = g.lineCap = 'round'; }
  rebuild() {
    const a = this.keep.getContext('2d'), b = this.glow.getContext('2d');
    a.globalCompositeOperation = b.globalCompositeOperation = 'source-over'; a.globalAlpha = b.globalAlpha = 1;
    a.clearRect(0, 0, this.W, this.H); b.clearRect(0, 0, this.W, this.H);
    for (const q of this.sets) {
      if (!q.px) continue;
      q.i = 0; q.live = [];
      this.layerSetup(a, q, (q.fade ?? .075) * this.dim, 1.05);
      for (const r of q.rides) { if (r[0] > this.t) break; q.i++; if (r[1] <= this.t) this.stroke(a, q.px[r[2]]); else q.live.push(r); }
      const lag = this.o.trail;
      for (const r of q.rides) { if (r[0] > this.t) break; const age = this.t - r[1]; if (age > 0 && age < lag * 2) { this.layerSetup(b, q, (q.glow ?? .5) * Math.exp(-age / lag * 1.6), 1.5); this.stroke(b, q.px[r[2]]); } }
    }
  }
  step(dt) {
    const a = this.keep.getContext('2d'), b = this.glow.getContext('2d');
    b.globalCompositeOperation = 'destination-out'; b.globalAlpha = Math.min(1, 1 - Math.exp(-dt / this.o.trail * 1.6)); b.fillStyle = '#000'; b.fillRect(0, 0, this.W, this.H);
    this.t += dt;
    for (const q of this.sets) {
      while (q.i < q.rides.length && q.rides[q.i][0] <= this.t) q.live.push(q.rides[q.i++]);
      q.live = q.live.filter(r => { if (r[1] > this.t) return true; this.layerSetup(a, q, (q.fade ?? .075) * this.dim, 1.05); this.stroke(a, q.px[r[2]]); this.layerSetup(b, q, q.glow ?? .5, 1.5); this.stroke(b, q.px[r[2]]); return false; });
    }
  }
  paint() {
    const g = this.g, k = this.k;
    g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1; g.clearRect(0, 0, this.W, this.H);
    g.strokeStyle = '#30302e'; g.lineWidth = k; g.globalAlpha = .9;
    for (const q of this.sets) for (const p of q.shore || []) this.stroke(g, p);
    g.globalCompositeOperation = 'lighter'; g.globalAlpha = 1; g.drawImage(this.keep, 0, 0); g.drawImage(this.glow, 0, 0);
    for (const q of this.sets) for (const r of q.live || []) {
      const z = Math.max(0, Math.min(1, (this.t - r[0]) / (r[1] - r[0])));
      this.layerSetup(g, q, .95, 1.8);
      const e = this.part(g, q, r[2], Math.max(0, z - .35), z);
      g.globalAlpha = 1; g.fillStyle = '#fff'; g.beginPath(); g.arc(e[0], e[1], 1.6 * k, 0, 7); g.fill();
    }
    if (!this.hold) this.range.value = this.t;
    const d = new Date(this.start + Math.min(this.t, this.span - 1) * 1000), lab = String(d.getUTCHours()).padStart(2, '0') + ':' + String(d.getUTCMinutes() - d.getUTCMinutes() % 5).padStart(2, '0');
    if (this.clockBox.textContent !== lab) { this.clockBox.textContent = lab; this.range.setAttribute('aria-valuetext', lab); }
  }
  loop(q) {
    requestAnimationFrame(z => this.loop(z));
    if (!this.on || !this.seen || !this.sets.length || !this.sets[0].px || document.hidden) { this.last = 0; return; }
    const dt = this.last ? Math.min(60, q - this.last) : 16; this.last = q;
    if (this.t < this.span) { this.step(dt / 1000 * this.span / this.o.seconds); this.rest = 0; } else if ((this.rest = (this.rest || 0) + dt) > 6000) { this.t = 0; this.rebuild(); }
    this.paint();
  }
}

// ---------- page chrome
export function chrome() {
  const bar = $('.bar'), solid = () => bar.classList.toggle('solid', scrollY > innerHeight * .75 || !$('.hero'));
  addEventListener('scroll', solid, { passive: true }); solid();
  const b = $('.contents'), toc = $('.toc');
  if (b && toc) {
    for (const x of $$('main [id] > .lead h2, main [id] > .split .words h2, main [data-toc]')) { const id = x.closest('[id]').id; toc.append(h('a', { href: '#' + id }, x.dataset.toc || x.textContent)); }
    const set = v => { toc.classList.toggle('open', v); b.setAttribute('aria-expanded', v); };
    b.onclick = () => set(!toc.classList.contains('open'));
    toc.onclick = e => e.target.closest('a') && set(false);
    addEventListener('keydown', e => e.key === 'Escape' && set(false));
    document.addEventListener('pointerdown', e => { if (!toc.contains(e.target) && !b.contains(e.target)) set(false); });
  }
}
