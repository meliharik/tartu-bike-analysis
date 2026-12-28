import { $, $$, h, s, load, whenNear, num, pct, signed, clock, lines, barRows, dotRows, columns, week, pick, legend, frame, tip, untip, stationMap, decode, trace, fit, lin, ticks, Exposure, chrome, COLOR, NAME, INK, QUIET, DAYS, MONTHS, numbers, esc } from './site.js';

const D = await load('page.json'), T = D.cities.tartu, Q = D.routes, M = D.more, WHITE = COLOR.tartu, DIM = '#7d7d7a';
chrome();
const water = load('water_tartu.json');
const nm = Object.fromEntries(T.stations.map(q => [q.sid, q.name]));

// ---------- hero
const hero = new Exposure($('.hero'), { seconds: 90, trail: 4800, layout: (w, H) => w > 900 ? [{ x: w * .36, y: 70, w: w * .6, h: H - 200 }] : [{ x: 12, y: 80, w: w - 24, h: H * .5 }] });
$('.hero .where').textContent = 'Friday 26 July 2019, every ride with a clean GPS track';
Promise.all([load('day_tartu.json'), water]).then(([day, w]) => hero.show([{ day, water: w, color: '#cfd3d8', fade: .085 }]));

// ---------- the month
{
  const v = M.days.map(d => d.electric + d.regular), wd = i => (new Date(M.days[i].date + 'T00:00Z').getUTCDay() + 6) % 7;
  columns($('#days'), { h: 300, v, y: { max: 6000, ticks: [0, 2000, 4000, 6000], fmt: num }, x: [0, 7, 14, 21, 28].map(i => [i + .5, String(i + 1)]), color: i => wd(i) >= 5 ? DIM : WHITE, tip: i => `<b>${DAYS[wd(i)]} ${i + 1} July</b><br>${num(v[i])} rides, ${num(M.days[i].electric)} electric<br>${num(M.days[i].temp)} °C, ${num(M.days[i].rain, 1)} mm rain`, aria: 'Rides per day in July 2019' });
  legend($('#days'), [['Workday', WHITE, 'dot'], ['Weekend', DIM, 'dot']]);
}
week($('#weekgrid'), T.week, WHITE);

// ---------- wandering
{
  const ks = ['tartu', 'oslo', 'helsinki', 'bergen', 'trondheim'].filter(k => D.wander[k]).sort((a, b) => D.wander[b].share - D.wander[a].share);
  barRows($('#wander'), ks.map(k => ({ name: NAME[k], v: D.wander[k].share, color: COLOR[k], hot: k === 'tartu' })), { min: 0, max: 40, fmt: v => num(v) + '%', name: '24%' });
  const x = [...Array(24).keys()], w = D.wander.tartu;
  lines($('#wanderday'), { h: 260, series: [{ name: 'Weekend', color: DIM, dash: true, x, y: w.weekend }, { name: 'Workday', color: WHITE, x, y: w.workday }], x: { dom: [0, 23], ticks: [0, 6, 12, 18, 23], fmt: String, tip: clock }, y: { dom: [0, 50], ticks: [0, 10, 20, 30, 40, 50], fmt: v => v + '%', tip: v => num(v) + '%' } });
}

// ---------- the concert
{
  const c = M.concert, a = 28, b = 50, arr = c.arrive.slice(a, b), dep = c.leave.slice(a, b), top = 42;
  legend($('#metallica'), [['Arriving', WHITE, 'dot'], ['Leaving', DIM, 'dot']]);
  frame($('#metallica'), 320, (svg, W, H) => {
    const x = lin(0, b - a, 30, W - 6), y = lin(-top, top, H - 30, 10), bw = (W - 36) / (b - a);
    for (const v of [-40, -20, 0, 20, 40]) { svg.append(s('line', { x1: 30, x2: W - 6, y1: y(v), y2: y(v), class: v ? 'grid' : 'base' })); const t = s('text', { x: 22, y: y(v) + 4.5, 'text-anchor': 'end' }); t.textContent = Math.abs(v); svg.append(t); }
    arr.forEach((v, i) => v && svg.append(s('rect', { x: x(i) + 1, y: y(v), width: bw - 2, height: y(0) - y(v) - 1, rx: 2, fill: WHITE })));
    dep.forEach((v, i) => v && svg.append(s('rect', { x: x(i) + 1, y: y(0) + 1, width: bw - 2, height: y(-v) - y(0) - 1, rx: 2, fill: DIM })));
    for (let i = 0; i <= b - a; i += 4) { const t = s('text', { x: x(i), y: H - 8, 'text-anchor': 'middle' }); t.textContent = clock((a + i) / 2); svg.append(t); }
    svg.onpointermove = e => { const r = svg.getBoundingClientRect(), i = Math.floor((e.clientX - r.left - 30) / bw); if (i < 0 || i >= b - a) return untip(); tip(`<b>${clock((a + i) / 2)}</b><br>${arr[i]} arrived, ${dep[i]} left`, e.clientX, e.clientY); };
    svg.onpointerleave = untip;
  });
}

// ---------- motor and hill
{
  const mid = b => (b.from + b.to) / 2, K = T.kinds;
  lines($('#climb'), { h: 340, right: 104, series: [{ name: 'Regular bike', color: DIM, x: K.regular.climb.bands.map(mid), y: K.regular.climb.bands.map(b => b.slower), dots: true }, { name: 'Electric bike', color: WHITE, x: K.electric.climb.bands.map(mid), y: K.electric.climb.bands.map(b => b.slower), dots: true }], x: { dom: [0, 2.8], ticks: [0, .5, 1, 1.5, 2, 2.5], fmt: v => v + '%', tip: v => `Average slope ${num(v, 2)}%`, label: 'Average slope between the two stations' }, y: { dom: [-10, 30], ticks: [-10, 0, 10, 20, 30], fmt: v => pct(v) } });
}

// ---------- streets
whenNear($('#streets'), async () => {
  const [S, w] = await Promise.all([load('streets.json'), water]), L = S.lines.map(l => decode(l, 4)), W = w.map(l => decode(l, 4));
  const NOTE = { ridden: 'Every street that carried at least six rides. Brighter means more.', shortest: 'The same rides, each sent along its shortest path. Main roads light up and the river paths go dark.', gap: 'White streets carry more rides than the shortest paths would give them, red streets carry fewer.' };
  let mode = 'ridden';
  const c = h('canvas', { role: 'img', 'aria-label': 'Street map of rides in Tartu' }); $('#streets').append(c);
  const max = Math.max(...S.ridden);
  const pts = []; L.forEach((l, i) => { if (S.ridden[i] > 60) for (let j = 0; j < l.length; j += 4) pts.push([l[j], l[j + 1]]); });
  const draw = () => {
    const wd = $('#streets').clientWidth, H = Math.max(380, Math.min(760, wd * .56)), k = Math.min(2, devicePixelRatio || 1), g = c.getContext('2d');
    c.width = wd * k; c.height = H * k; c.style.height = H + 'px'; g.scale(k, k);
    const f = fit(pts, wd, H, { t: 20, r: 20, b: 20, l: 20 });
    const go = l => { g.beginPath(); for (let j = 0; j < l.length; j += 2) j ? g.lineTo(f.x(l[j]), f.y(l[j + 1])) : g.moveTo(f.x(l[0]), f.y(l[1])); g.stroke(); };
    g.lineCap = g.lineJoin = 'round'; g.strokeStyle = '#2c2c2a'; g.lineWidth = 1; W.forEach(go);
    g.globalCompositeOperation = 'lighter';
    const order = L.map((_, i) => i);
    if (mode === 'gap') {
      const d = i => S.ridden[i] - S.shortest[i]; order.sort((a, b) => Math.abs(d(a)) - Math.abs(d(b)));
      for (const i of order) { const v = d(i), a = Math.min(1, Math.sqrt(Math.abs(v) / 420)); if (a < .1) continue; g.strokeStyle = v > 0 ? '#f3f3f1' : '#ff3b30'; g.globalAlpha = a; g.lineWidth = .8 + 3 * a; go(L[i]); }
    } else for (const i of order) { const v = S[mode][i] / max; if (v <= 0) continue; const a = Math.pow(v, .5); g.strokeStyle = '#e4e8ee'; g.globalAlpha = Math.min(1, .1 + a); g.lineWidth = .6 + 3.6 * a; go(L[i]); }
    g.globalAlpha = 1; g.globalCompositeOperation = 'source-over';
  };
  new ResizeObserver(() => requestAnimationFrame(draw)).observe($('#streets'));
  pick($('#streetpick'), [{ name: 'Where people rode', k: 'ridden' }, { name: 'Where the shortest path goes', k: 'shortest' }, { name: 'The difference', k: 'gap' }], it => { mode = it.k; $('#streetnote').textContent = NOTE[mode]; draw(); });
});
{
  const F = Q.preferences.feels_like;
  barRows($('#taste'), [{ name: 'Main road', v: F.main }, { name: 'Busy street', v: F.busy }, { name: 'Calm street', v: 1 }, { name: 'Cycle path or lane', v: F.bike }], { min: 0, max: 2, fmt: v => num(v, 2) + ' m', color: WHITE, name: '36%' });
}

// ---------- given start and end
{
  const L = Q.ladder, R = [['shortest path', 'Shortest path'], ['learned street taste', 'Path by street taste'], ['turn by turn model', 'Turn by turn model'], ['streets others used', 'Streets others used'], ['pick among candidates', 'Learned choice among ten paths']];
  const rows = R.map(([k, n]) => ({ name: n, v: L[k].overlap, tip: `<b>${n}</b><br>${num(L[k].overlap, 1)}% of the way<br>nearly all of it for ${num(L[k].nearly_all)}% of rides<br>less than half for ${num(L[k].mostly_wrong)}%` }));
  rows.push({ name: 'Another rider, same two stands', note: 'how much people agree', v: Q.ranker.riders_agree, color: DIM }, { name: 'Best of its three favourites', v: Q.ranker.best_of_three }, { name: 'Best of all ten', note: 'if it always chose right', v: Q.ranker.best_candidate, color: DIM });
  barRows($('#routeladder'), rows, { min: 0, max: 80, fmt: v => num(v) + '%', color: WHITE, name: '46%', val: '52px' });
  const t = Q.turns;
  barRows($('#junctions'), [['random', 'Any way out'], ['straight on', 'Straight on'], ['shortest way', 'The shortest way'], ['what others did', 'What others did here'], ['turn model', 'Turn model']].map(([k, n]) => ({ name: n, v: t[k] })), { min: 0, max: 100, fmt: v => num(v) + '%', color: WHITE, name: '38%', val: '52px' });
}

// ---------- the rides
const rides = D.rides.map(r => ({ ...r, xy: { ridden: decode(r.ridden, 4), shortest: decode(r.shortest, 4), model: decode(r.model, 4) } }));
whenNear($('#ridemap'), async () => {
  const w = (await water).map(l => decode(l, 4)), S = await load('streets.json'), net = S.lines.map(l => decode(l, 4)).filter((_, i) => S.ridden[i] >= 40);
  let i = 8;
  legend($('#ridemap'), [['The real ride', INK], ['Shortest path', '#6f6f6c', 'dash'], ['Model', '#c69612']]);
  const draw = () => {
    const r = rides[i];
    $('#ridename').textContent = `${NAME.tartu}, ${r.start}`;
    $('#ride').setAttribute('aria-valuetext', `${nm[r.o]} to ${nm[r.d]}, ${r.fit}% of the way right`);
    frame($('#ridemap'), W => Math.max(340, Math.min(560, W * .42)), (svg, W, H) => {
      const pts = []; for (const l of Object.values(r.xy)) for (let j = 0; j < l.length; j += 2) pts.push([l[j], l[j + 1]]);
      const wide = W > 760, f = fit(pts, W, H, { t: 40, r: 40, b: 40, l: wide ? 330 : 40 }), id = 'rm';
      svg.append(s('clipPath', { id }, s('rect', { width: W, height: H })));
      const g = s('g', { 'clip-path': `url(#${id})`, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' });
      net.forEach(l => g.append(s('path', { d: trace(l, f), stroke: '#1f1f1e', 'stroke-width': 1.5 }))); w.forEach(l => g.append(s('path', { d: trace(l, f), stroke: '#2f2f2d' })));
      g.append(s('path', { d: trace(r.xy.shortest, f), stroke: '#6f6f6c', 'stroke-width': 2, 'stroke-dasharray': '2 6' }), s('path', { d: trace(r.xy.ridden, f), stroke: INK, 'stroke-width': 7, opacity: .95 }), s('path', { d: trace(r.xy.model, f), stroke: '#c69612', 'stroke-width': 2.6 }));
      svg.append(g);
      const L = r.xy.ridden, dot = (x, y, fill) => svg.append(s('circle', { cx: f.x(x), cy: f.y(y), r: 7, fill, stroke: '#000', 'stroke-width': 2.5 }));
      dot(L[0], L[1], '#8f8f8c'); dot(L.at(-2), L.at(-1), INK);
      if (wide) [[`${nm[r.o]}`, 'on', 40], [`to ${nm[r.d]}`, 'on', 62], [`${num(r.km, 1)} km`, '', 90], [`Shortest path covers ${r.short}%`, '', 112], [`Model covers ${r.fit}%`, 'on', 134]].forEach(([t, c, y]) => { const e = s('text', { x: 0, y, class: c, style: 'font-size:16px' }); e.textContent = t; svg.append(e); });
    }, `Ride from ${nm[r.o]} to ${nm[r.d]}`);
    $('#ridenote')?.remove();
    if ($('#ridemap').clientWidth <= 760) $('#ridemap').after(h('p', { class: 'small', id: 'ridenote', style: 'margin-top:10px' }, `${nm[r.o]} to ${nm[r.d]}, ${num(r.km, 1)} km. Shortest path covers ${r.short}%, model ${r.fit}%.`));
  };
  $('#ride').oninput = e => { i = +e.target.value; draw(); }; draw();
});

// ---------- where is it heading
whenNear($('#headmap'), async () => {
  const w = (await water).map(l => decode(l, 4)), P = [[8, 'A ride of 2.3 km']], st = T.stations.filter(q => q.active || q.per_day > 1), order = [4, 6, 8, 9, 10, 3].filter(i => rides[i]);
  const la0 = T.center[0], k0 = Math.cos(la0 * Math.PI / 180) * 111320, xy = Object.fromEntries(T.stations.map(q => [q.sid, [(q.lon - T.center[1]) * k0, -(q.lat - la0) * 110574]]));
  let r = rides[order[0]];
  const draw = () => {
    const n = +$('#head').value, g0 = r.guess[n], L = r.xy.ridden;
    $('#headname').textContent = n ? `${n * 10}% of the ride` : 'Just unlocked'; $('#head').setAttribute('aria-valuetext', $('#headname').textContent);
    frame($('#headmap'), W => Math.max(340, Math.min(600, W * .72)), (svg, W, H) => {
      const pts = st.map(q => xy[q.sid]), f = fit(pts.concat([[L[0], L[1]]]), W, H, { t: 24, r: 24, b: 24, l: 24 }), id = 'hm';
      svg.append(s('clipPath', { id }, s('rect', { width: W, height: H })));
      const g = s('g', { 'clip-path': `url(#${id})`, fill: 'none', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }); w.forEach(l => g.append(s('path', { d: trace(l, f), stroke: '#2f2f2d' })));
      const c = [0]; for (let j = 2; j < L.length; j += 2) c.push(c.at(-1) + Math.hypot(L[j] - L[j - 2], L[j + 1] - L[j - 1]));
      const stop = c.at(-1) * n / 10, seen = [f.x(L[0]) + ' ' + f.y(L[1])]; let hx = L[0], hy = L[1];
      for (let j = 1; j < c.length; j++) { if (c[j] >= stop) { const z = (stop - c[j - 1]) / (c[j] - c[j - 1] || 1); hx = L[2 * j - 2] + z * (L[2 * j] - L[2 * j - 2]); hy = L[2 * j - 1] + z * (L[2 * j + 1] - L[2 * j - 1]); seen.push(f.x(hx) + ' ' + f.y(hy)); break; } seen.push(f.x(L[2 * j]) + ' ' + f.y(L[2 * j + 1])); }
      g.append(s('path', { d: 'M' + seen.join('L'), stroke: INK, 'stroke-width': 3.5 }));
      svg.append(g);
      for (const q of st) svg.append(s('circle', { cx: f.x(xy[q.sid][0]), cy: f.y(xy[q.sid][1]), r: 2.6, fill: '#5c5c59' }));
      for (const [d, p] of [...g0].reverse()) if (xy[d]) { const e = s('circle', { cx: f.x(xy[d][0]), cy: f.y(xy[d][1]), r: 4 + 2.6 * Math.sqrt(p), fill: '#c69612', 'fill-opacity': d === r.d ? .9 : .38, stroke: d === r.d ? '#000' : '#c69612', 'stroke-width': 1.5 }); e.onpointermove = v => tip(`<b>${esc(nm[d])}</b><br>${num(p, 1)}%`, v.clientX, v.clientY); e.onpointerleave = untip; svg.append(e); }
      svg.append(s('circle', { cx: f.x(hx), cy: f.y(hy), r: 6, fill: INK, stroke: '#000', 'stroke-width': 2 }));
      if (n === 9) { const [x, y] = xy[r.d]; svg.append(s('circle', { cx: f.x(x), cy: f.y(y), r: 14, fill: 'none', stroke: INK, 'stroke-width': 1.5 })); }
    }, 'A ride and its likely ends');
    $('#headlist').replaceChildren(h('h3', { style: 'margin-bottom:10px' }, `From ${nm[r.o]} at ${r.start}`), h('table', {}, h('thead', {}, h('tr', {}, h('th', {}, 'Likely end'), h('th', { class: 'n' }, 'Chance'))), h('tbody', {}, g0.map(([d, p]) => h('tr', {}, h('td', {}, nm[d], d === r.d ? h('span', { style: 'color:#c69612' }, ' (it went here)') : null), h('td', { class: 'n' }, num(p, 1) + '%'))))), ...(g0.some(q => q[0] === r.d) ? [] : [h('p', { class: 'small', style: 'margin-top:10px' }, 'The real end is not among the first five yet.')]));
  };
  pick($('#headpick'), order.map((i, j) => ({ name: 'Ride ' + (j + 1), i })), it => { r = rides[it.i]; draw(); });
  $('#head').oninput = draw;
});
{
  const H = Q.heading, x = H.map(q => q.after);
  lines($('#headcurve'), { h: 360, right: 150, series: [{ name: 'Among the first three', color: DIM, x, y: H.map(q => q.top3) }, { name: 'First guess', color: WHITE, x, y: H.map(q => q.top1) }, { name: 'The nearest station', color: '#8a6a0c', dash: true, x, y: H.map(q => q.nearest) }], x: { dom: [0, 90], ticks: [0, 20, 40, 60, 80], fmt: v => v + '%', tip: v => `After ${v}% of the ride` }, y: { dom: [0, 100], ticks: [0, 25, 50, 75, 100], fmt: v => v + '%', tip: v => num(v) + '%' } });
}

// ---------- forecast
if ($('#ladder')) {
  const f = T.forecast, R = [['same hour last week', 'Same hour last week'], ['usual level', 'Usual level'], ['boosted trees', 'Boosted trees'], ['network, no graph', 'Network, no graph'], ['station graph', 'Station graph'], ['station and route graph', 'Station and route graph']], top = 80;
  barRows($('#ladder'), R.map(([m, n]) => ({ name: n, v: f.models[m].r2 * 100, color: m === 'usual level' ? WHITE : DIM, hot: m === 'usual level' })), { min: 0, max: top, fmt: v => num(v, 1) + '%', name: '38%' });
  $$('#ladder .track').forEach(t => t.append(h('div', { class: 'zero', style: `left:${f.ceiling * 100 / top * 100}%;background:repeating-linear-gradient(#8f8f8c 0 3px,transparent 3px 6px)` })));
}
if ($('#transfer') && D.transfer) {
  const H = D.transfer.histories, x = H.map(q => q.days), g = k => H.map(q => q.models[k] ? Math.max(0, q.models[k].r2 * 100) : null);
  lines($('#transfer'), { h: 340, right: 150, series: [{ name: 'Usual level', color: DIM, dash: true, x, y: g('usual level') }, { name: 'Trained on Tartu', color: '#8a6a0c', x, y: g('local, two graphs'), dots: true }, { name: 'Trained elsewhere', color: '#c69612', x, y: g('borrowed, two graphs'), dots: true }, { name: 'Elsewhere, then tuned', color: WHITE, x, y: g('tuned, two graphs'), dots: true }], x: { dom: [0, 15], ticks: [1, 3, 7, 14], fmt: v => v === 1 ? '1 day' : v + ' days', tip: v => `${v} ${v === 1 ? 'day' : 'days'} of history`, label: 'Days of history in Tartu' }, y: { dom: [30, 65], ticks: [30, 40, 50, 60], fmt: v => v + '%', tip: v => num(v, 1) + '%', base: 30 } });
}
