/* Wordle Prediction Lab: dashboard. Reads data/state.json (written by lab/lab.py). No libraries. */
const $ = (s, e = document) => e.querySelector(s), $$ = (s, e = document) => [...e.querySelectorAll(s)];
const REPO = 'https://github.com/nancynyawira141/wordle-prediction-lab';
const COL = { combined: '#6fb868', historical: '#6aa6ff', language: '#e0c552', pattern: '#a98bff', repeat: '#ff9f6b', unused: '#8f9aab', random: '#5b6370' };
let S, mode = 'backtest', hmode = 'live';

const pct = (p, d) => p == null ? '–' : (p * 100).toFixed(d ?? (p < .001 ? 2 : p < .1 ? 1 : 0)) + '%';
const fmt = n => n.toLocaleString('en-US');
const dlabel = iso => new Date(iso + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric', timeZone: 'UTC' });
const dfull = iso => new Date(iso + 'T12:00:00Z').toLocaleDateString('en-US', { weekday: 'long', month: 'long', day: 'numeric', year: 'numeric', timeZone: 'UTC' });
const azTime = iso => new Date(iso).toLocaleString('en-US', { timeZone: 'America/Phoenix', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit' }) + ' Arizona time';
const tiles = (w, cls = '', t = 'g') => `<span class="tiles ${cls}">${[...w.toUpperCase()].map((c, i) => `<span class="tile ${t}" style="animation-delay:${i * .08}s">${c}</span>`).join('')}</span>`;
const L = m => S.labels[m] || m;

function rankBadge(r, pool, inPool) {
  r = Math.round(r);
  if (!inPool) return '<span class="pill">⚪ not on the list</span>';
  if (r === 1) return '<span class="pill g">🟢 #1 exact</span>';
  if (r <= 3) return `<span class="pill g">🟢 #${r}</span>`;
  if (r <= 10) return `<span class="pill y">🟡 #${r}</span>`;
  if (r <= 50) return `<span class="pill y">🟠 #${r}</span>`;
  return `<span class="pill r">🔴 #${fmt(r)}</span>`;
}

/* ---------------------------------------------------------------- tiny SVG charts */
function lineChart(el, xs, series, o = {}) {
  const W = 760, H = o.h || 300, m = { l: 48, r: 14, t: 10, b: 28 }, iw = W - m.l - m.r, ih = H - m.t - m.b;
  let lo = Infinity, hi = -Infinity; series.forEach(s => s.v.forEach(v => { if (v != null) { lo = Math.min(lo, v); hi = Math.max(hi, v); } }));
  if (o.zero) { lo = Math.min(lo, 0); hi = Math.max(hi, 0); } if (o.min != null) lo = o.min; const clampLo = o.min != null; const pad = (hi - lo) * .06 || 1; if (!clampLo) lo -= pad; hi += pad;
  const X = i => m.l + iw * i / Math.max(1, xs.length - 1), Y = v => m.t + ih * (1 - (v - lo) / (hi - lo));
  const ticks = 5, yt = [...Array(ticks + 1)].map((_, i) => lo + (hi - lo) * i / ticks);
  const xt = [0, .25, .5, .75, 1].map(f => Math.round(f * (xs.length - 1)));
  el.innerHTML = `<div class="legend">${series.map(s => `<span><i style="background:${s.c}"></i>${s.n}</span>`).join('')}</div>
  <svg class="chart" viewBox="0 0 ${W} ${H}">${yt.map(v => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="#222831"/><text x="${m.l - 6}" y="${Y(v) + 4}" text-anchor="end">${o.fy ? o.fy(v) : v.toFixed(1)}</text>`).join('')}
  ${o.zero ? `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(0)}" y2="${Y(0)}" stroke="#4a515c"/>` : ''}
  ${xt.map(i => `<text x="${X(i)}" y="${H - 8}" text-anchor="middle">${xs[i] ? xs[i].slice(0, 7) : ''}</text>`).join('')}
  ${series.map(s => `<path d="${s.v.map((v, i) => v == null ? '' : (i && s.v[i - 1] != null ? 'L' : 'M') + X(i).toFixed(1) + ',' + Y(v).toFixed(1)).join('')}" fill="none" stroke="${s.c}" stroke-width="${s.w || 2}" ${s.d ? 'stroke-dasharray="5 4"' : ''}/>`).join('')}
  <line class="cur" y1="${m.t}" y2="${H - m.b}" stroke="#fff" stroke-opacity=".35" style="display:none"/><rect x="${m.l}" y="${m.t}" width="${iw}" height="${ih}" fill="transparent"/></svg>`;
  const svg = $('svg', el), cur = $('.cur', el), tip = $('#tip');
  svg.onmousemove = e => { const r = svg.getBoundingClientRect(), f = ((e.clientX - r.left) / r.width * W - m.l) / iw, i = Math.max(0, Math.min(xs.length - 1, Math.round(f * (xs.length - 1))));
    cur.setAttribute('x1', X(i)); cur.setAttribute('x2', X(i)); cur.style.display = ''; tip.style.display = 'block'; tip.style.left = e.clientX + 14 + 'px'; tip.style.top = e.clientY + 10 + 'px';
    tip.innerHTML = `<b>${xs[i]}</b><br>` + series.map(s => `<span style="color:${s.c}">●</span> ${s.n}: ${s.v[i] == null ? '–' : (o.fy ? o.fy(s.v[i]) : s.v[i].toFixed(2))}`).join('<br>'); };
  svg.onmouseleave = () => { cur.style.display = 'none'; tip.style.display = 'none'; };
}
function barChart(el, labels, series, o = {}) {
  const W = 760, H = o.h || 260, m = { l: 44, r: 10, t: 10, b: 44 }, iw = W - m.l - m.r, ih = H - m.t - m.b;
  const hi = o.max || Math.max(...series.flatMap(s => s.v)) * 1.1 || 1, bw = iw / labels.length, k = series.length;
  el.innerHTML = `<div class="legend">${series.map(s => `<span><i style="background:${s.c}"></i>${s.n}</span>`).join('')}</div><svg class="chart" viewBox="0 0 ${W} ${H}">
  ${[0, .25, .5, .75, 1].map(f => `<line x1="${m.l}" x2="${W - m.r}" y1="${m.t + ih * (1 - f)}" y2="${m.t + ih * (1 - f)}" stroke="#222831"/><text x="${m.l - 6}" y="${m.t + ih * (1 - f) + 4}" text-anchor="end">${o.fy ? o.fy(hi * f) : (hi * f).toFixed(0)}</text>`).join('')}
  ${labels.map((lb, i) => series.map((s, j) => { const h = ih * s.v[i] / hi, x = m.l + i * bw + bw * .12 + (bw * .76 / k) * j; return `<rect x="${x}" y="${m.t + ih - h}" width="${bw * .76 / k - 1}" height="${h}" rx="3" fill="${s.c}"><title>${lb} · ${s.n}: ${o.fy ? o.fy(s.v[i]) : s.v[i]}</title></rect>`; }).join('') + `<text x="${m.l + i * bw + bw / 2}" y="${H - 22}" text-anchor="middle">${lb}</text>`).join('')}</svg>`;
}

/* ---------------------------------------------------------------- sections */
function countdown() {
  const t = new Date(), az = new Date(t.getTime() - 7 * 3600e3), nx = Date.UTC(az.getUTCFullYear(), az.getUTCMonth(), az.getUTCDate() + 1, 7, 0, 0), s = Math.max(0, Math.floor((nx - t) / 1000));
  return `${String(Math.floor(s / 3600)).padStart(2, '0')}:${String(Math.floor(s % 3600 / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`;
}
function gauge(level, word) {
  const cols = ['#e0605a', '#ff9f6b', '#e0c552', '#9ad06b', '#4fd8a8'], cx = 110, cy = 104, r = 84, P = a => [cx + r * Math.cos(a * Math.PI / 180), cy + r * Math.sin(a * Math.PI / 180)];
  const arcs = cols.map((c, i) => { const a0 = 180 + i * 36 + 1.5, a1 = 180 + (i + 1) * 36 - 1.5, p0 = P(a0), p1 = P(a1); return `<path d="M${p0[0]},${p0[1]} A${r},${r} 0 0 1 ${p1[0]},${p1[1]}" stroke="${c}" stroke-width="18" fill="none" opacity="${i <= level ? 1 : .28}"/>`; }).join('');
  const na = 180 + level * 36 + 18, nx = cx + (r - 20) * Math.cos(na * Math.PI / 180), ny = cy + (r - 20) * Math.sin(na * Math.PI / 180);
  return `<svg viewBox="0 0 220 128" class="gauge">${arcs}<line x1="${cx}" y1="${cy}" x2="${nx}" y2="${ny}" stroke="#fff" stroke-width="4" stroke-linecap="round"/><circle cx="${cx}" cy="${cy}" r="8" fill="#fff"/><circle cx="${cx}" cy="${cy}" r="3.5" fill="#12151a"/>
   <text x="14" y="124" font-size="10" fill="#e0605a">unsure</text><text x="206" y="124" font-size="10" text-anchor="end" fill="#4fd8a8">confident</text></svg>`;
}
const RC = ['#e0c552', '#c2c84e', '#9ad06b', '#6fb868', '#4fd8a8', '#4fd0c8', '#58b8e8', '#6aa6ff', '#8d98ff', '#a98bff'];
function kpiHtml() {
  const T = S.tomorrow; if (!T) return '';
  const bt = S.backtest && S.backtest.metrics_oos && S.backtest.metrics_oos.combined, lift = T.top10_mass / (10 / T.pool_size);
  const k = (c, big, lab, sub) => `<div class="kpi" style="--c:${c}"><b>${big}</b><span>${lab}</span><small>${sub}</small></div>`;
  return `<div class="kpis">${k('#6aa6ff', fmt(T.pool_size), 'candidate words', 'everything it could be')}${k('#6fb868', fmt(T.unused_in_pool), 'never used', 'fresh words in the pile')}${k('#e0c552', pct(T.top10_mass, 1), 'in its top 10', `${lift.toFixed(0)}× a random 10`)}${k('#ff7eb6', bt ? Math.exp(bt.skill_vs_random).toFixed(1) + '×' : '–', 'better than random', 'replay of 2025 → now')}${k('#a98bff', S.live.days, 'live scores so far', S.live.days ? 'locked in advance' : 'first one arrives Dec 19')}</div>`;
}
function forecastHtml() {
  const T = S.tomorrow, Y = S.today; if (!T) return '<div class="card">No forecast has been locked yet.</div>';
  const top = T.top.combined.slice(0, 10), mx = top[0][1];
  const agree = w => ['historical', 'language', 'pattern', 'repeat'].filter(m => T.top[m].some(x => x[0] === w)).map(m => `<b>${L(m)}</b>`).join('');
  const names = { A: 'Letter pattern', B: 'Everyday-ness', C: 'Recent-answer fit', prior: 'Never used before' };
  const w1 = T.why[0];
  const conf = ['Very low', 'Low', 'Low–Medium', 'Medium', 'Higher']; const ci = conf.indexOf(T.confidence);
  return `<section id="forecast"><div class="hero">
   <div class="card"><div class="kicker"><i></i>Tomorrow's forecast · locked</div>
    <h1 class="rb">${dfull(T.date)}</h1><div class="deco">${['g','y','n','g','y'].map((t,i)=>`<span class="tile ${t}" style="animation:flip .6s ${i*.1}s both,bob 3s ${i*.25}s ease-in-out infinite">${'GUESS'[i]}</span>`).join('')}</div><p class="lead">Puzzle #${fmt(T.number)}. These are the ten best single guesses. Each one is a long shot (see below), because the answer is not decided by anything we can see.</p>
    <div style="margin-top:10px">${top.map((x, i) => `<div class="pick ${i ? '' : 'first'}"><span class="rk">#${i + 1}</span>${tiles(x[0], i ? 'sm' : '', i ? 'o' : 'o gold')}<div><div class="pbar"><i style="width:${x[1] / mx * 100}%;background:linear-gradient(90deg,${RC[i]}99,${RC[i]})"></i></div><div class="agree">${agree(x[0]) ? 'Also in the top 10 of: ' + agree(x[0]) : 'No other model has it in its top 10'}</div></div><span class="pct">${pct(x[1])}</span></div>`).join('')}</div>
    <div class="lock">🔒<div><b>Locked ${azTime(T.created_at_utc)}</b> using answers through ${dlabel(T.history_through)}. It cannot be changed afterwards: the file is saved once and GitHub's history shows when. <a href="${REPO}/commits/main/data/predictions/${T.date}.json" target="_blank">Check the lock time ↗</a></div></div></div>
   <div class="grid" style="align-content:start">
    <div class="card"><h3>How sure is the model?</h3>${gauge(ci, T.confidence)}<div class="big-n gtxt" style="text-align:center;margin-top:6px">${T.confidence}</div>
     <p class="small mut" style="margin:6px 0 0">It is effectively choosing among about <b style="color:#fff">${fmt(T.effective_candidates)}</b> words (of ${fmt(T.pool_size)} candidates, ${fmt(T.unused_in_pool)} never used). Its top 10 together hold <b style="color:#fff">${pct(T.top10_mass)}</b>. A guess at random would hold ${pct(10 / T.pool_size)}.</p></div>
    <div class="card why"><h3>Why ${w1.word.toUpperCase()}?</h3>${Object.entries(w1.scores).filter(([k]) => k === 'prior' || T.weights[k] > 0).map(([k, v]) => `<div class="row"><span>${names[k]}</span><div class="pbar"><i style="width:${v}%"></i></div><b>${v}</b></div>`).join('')}<p class="small mut" style="margin:6px 0 0">Each score (0–100) says what share of candidate words it beats on that signal.${T.weights.C === 0 ? ' The recent-answer signal currently has weight 0: the backtest found no measurable signal there.' : ''}</p></div>
    <div class="card"><h3>Is your word on the list?</h3><input class="look" id="lk" maxlength="5" placeholder="CRATE"> <span id="lkout" class="small mut" style="margin-left:8px">Type any 5-letter word.</span></div>
   </div></div>
   ${kpiHtml()}${explainHtml()}
   <div class="grid g3" style="margin-top:16px">
    <div class="card"><h3>Today · ${S.today ? dlabel(S.today.date) : dlabel(S.az_date)}</h3>${Y ? `<div class="pick first" style="border:0;grid-template-columns:auto 1fr auto"><span>${tiles(Y.top.combined[0][0], 'sm', 'o')}</span><span class="small mut">locked top guess</span><b class="pct">${pct(Y.top.combined[0][1])}</b></div><p class="small mut" style="margin:4px 0 0">Locked yesterday. The answer stays hidden here until the day is over, so nothing is spoiled if you have not played yet. <b>Next scoring in <span id="cd">${countdown()}</span></b> (midnight Arizona time).</p>` : `<p class="small mut">No locked forecast for today: the lab started later. The first locked forecast (${S.tomorrow ? dlabel(S.tomorrow.date) : 'soon'}) is scored after midnight Arizona time the day after it is played.</p>`}</div>
    ${S.postmortem ? pmHtml() : '<div class="card"><h3>First review</h3><p class="small mut">After the first locked forecast has been played, a plain-language review of how it did appears here.</p></div>'}
    <div class="card"><h3>Status</h3><p class="small" style="margin:0">Updated ${azTime(S.generated_at)}.<br>${fmt(S.puzzles_known)} past answers known (through ${dlabel(S.history_through)}).<br>Live record: <b>${S.live.days}</b> scored forecast${S.live.days === 1 ? '' : 's'}.<br>Model version ${S.version}.</p></div>
   </div></section>`;
}
/* ---------------------------------------------------------------- Wordle feedback, keyboard, time machine */
function feedback(g, a) {
  const res = Array(5).fill('n'), cnt = {};
  for (let i = 0; i < 5; i++) if (g[i] === a[i]) res[i] = 'g'; else cnt[a[i]] = (cnt[a[i]] || 0) + 1;
  for (let i = 0; i < 5; i++) if (res[i] !== 'g' && cnt[g[i]] > 0) { res[i] = 'y'; cnt[g[i]]--; }
  return res;
}
const fbTiles = (w, a, cls = '') => { const f = feedback(w, a); return `<span class="tiles ${cls}">${[...w.toUpperCase()].map((c, i) => `<span class="tile ${f[i]}" style="animation-delay:${i * .12}s">${c}</span>`).join('')}</span>`; };
function keyboardHtml() {
  const Lt = S.letters; if (!Lt) return '';
  const mx = Math.max(...Lt.any), rows = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'];
  const key = c => { const v = Lt.any[c.charCodeAt(0) - 97], f = v / mx; return `<span class="key" style="background:rgba(83,141,78,${.12 + .88 * f});border-color:rgba(111,184,104,${.25 + .6 * f})" title="${c.toUpperCase()}: in ${pct(v, 0)} of the model's probability-weighted answers"><b>${c.toUpperCase()}</b><i>${Math.round(v * 100)}%</i></span>`; };
  const pos = Lt.pos.map(r => r.map((v, i) => [i, v]).sort((a, b) => b[1] - a[1]).slice(0, 3));
  return `<div class="grid g2" style="margin-top:16px"><div class="card"><h3>Which letters look likeliest tomorrow?</h3><p class="small mut" style="margin:0 0 8px">Brighter key = the letter appears in more of the model's probability-weighted guesses (percent = chance it is somewhere in the word).</p><div class="kb">${rows.map(r => `<div>${[...r].map(key).join('')}</div>`).join('')}</div></div>
   <div class="card"><h3>Letter by letter</h3><p class="small mut" style="margin:0 0 8px">The single most likely letter in each position, with the runners-up. This is not a word, just the model's consensus.</p>
   <div class="cons">${pos.map(p => `<div><span class="tile o ${p[0][1] > .12 ? 'gold' : ''}">${String.fromCharCode(97 + p[0][0]).toUpperCase()}</span><b>${pct(p[0][1], 0)}</b><small>${p.slice(1).map(x => String.fromCharCode(97 + x[0]).toUpperCase() + ' ' + pct(x[1], 0)).join(' · ')}</small></div>`).join('')}</div></div></div>`;
}
let tmI = null;
function machineHtml() {
  const R = S.replay && S.replay.days; if (!R || !R.length) return '';
  return `<section id="machine"><div class="sect-h"><h2>⏳ Time machine</h2><p>Pick any recent day and see what the lab would have guessed, using only what was known two days earlier. Colours are the real Wordle rules.</p></div>
   <div class="card"><div class="tm-ctl"><button class="btn" id="tmprev">◀ Earlier</button><select id="tmsel">${R.map((d, i) => `<option value="${i}">${dlabel(d.date)} · #${d.n}</option>`).reverse().join('')}</select><button class="btn" id="tmnext">Later ▶</button><span class="pill">Replay · not locked in advance</span></div><div id="tmbody"></div></div></section>`;
}
function tmFill() {
  const R = S.replay.days; if (tmI == null) tmI = R.length - 1; tmI = Math.max(0, Math.min(R.length - 1, tmI)); const d = R[tmI]; $('#tmsel').value = tmI;
  const rank = Math.round(d.ranks.combined), guesses = d.top.slice(0, 10);
  const fb = guesses.map(([w]) => feedback(w, d.answer)); const score = f => f.filter(x => x === 'g').length * 2 + f.filter(x => x === 'y').length;
  const bi = fb.map(score).indexOf(Math.max(...fb.map(score))), bf = fb[bi], g = bf.filter(x => x === 'g').length, y = bf.filter(x => x === 'y').length;
  const verdict = d.in_pool ? (rank === 1 ? ['g', '🟢 Exact hit'] : rank <= 10 ? ['y', '🟡 Top 10'] : rank <= 100 ? ['y', '🟠 Top 100'] : ['r', '🔴 Miss']) : ['', '⚪ A word outside our list'];
  const models = [...S.models, ...S.baselines].map(m => `<tr><td>${L(m)}</td><td>#${fmt(Math.round(d.ranks[m]))}</td></tr>`).join('');
  $('#tmbody').innerHTML = `<div class="tm"><div class="board">${guesses.map(([w, p], i) => `<div class="brow">${fbTiles(w, d.answer, 'mid')}<span class="bp"><b>#${i + 1}</b> ${pct(p, 1)}</span></div>`).join('')}<div class="brow ans">${tiles(d.answer, 'big', 'g')}<span class="bp"><b>Real answer</b></span></div></div>
   <div><div class="card inner"><div class="pill ${verdict[0]}" style="font-size:14px">${verdict[1]}</div><p style="margin:10px 0 4px;font-size:17px">The real answer, <b>${d.answer.toUpperCase()}</b>, ranked <b>#${fmt(rank)}</b> of ${fmt(d.pool)} candidates.</p>
    <p class="small mut" style="margin:0">The model had given it ${pct(d.prob, 3)}. It knew answers only through ${dlabel(d.history_through)}.${d.occasion ? ' Festive day: ' + d.occasion + '.' : ''}</p>
    <p class="small" style="margin:10px 0 0">Closest of the top 10: <b>${guesses[bi][0].toUpperCase()}</b> (${g} green, ${y} yellow).</p>
    <div style="margin-top:12px;display:flex;gap:8px;flex-wrap:wrap"><button class="btn" id="tmshare">Copy emoji card</button><button class="btn" id="tmimg">Download image</button></div><div id="tmmsg" class="small mut" style="margin-top:6px"></div></div>
    <div class="card inner scroll" style="margin-top:12px"><h3>Rank by model</h3><table><tr><th>Model</th><th>Real answer's rank</th></tr>${models}</table></div></div></div>`;
  $('#tmshare').onclick = () => { const E = { g: '🟩', y: '🟨', n: '⬛' }; const t = `Nyawy's Wordle Prediction Lab · ${dlabel(d.date)} (#${d.n})\n` + fb.map(f => f.map(x => E[x]).join('')).join('\n') + `\n🟩🟩🟩🟩🟩 real answer\nIt ranked #${fmt(rank)} of ${fmt(d.pool)} in our list. (top 10 guesses shown)\n${location.href.split('#')[0]}`; navigator.clipboard.writeText(t).then(() => $('#tmmsg').textContent = 'Copied. Paste it anywhere.', () => $('#tmmsg').textContent = 'Could not copy automatically.'); };
  $('#tmimg').onclick = () => downloadCard(d, guesses, fb, rank);
}
function downloadCard(d, guesses, fb, rank) {
  const T = 56, G = 7, W = 760, H = 210 + (guesses.length + 1) * (T + G) + 130, c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d');
  const bg = x.createLinearGradient(0, 0, W, H); bg.addColorStop(0, '#12161b'); bg.addColorStop(1, '#0b0d10'); x.fillStyle = bg; x.fillRect(0, 0, W, H);
  x.fillStyle = '#fff'; x.textAlign = 'center'; x.font = 'bold 40px Georgia, serif'; x.fillText("Nyawy's Wordle Prediction Lab", W / 2, 62);
  x.fillStyle = '#8f9aab'; x.font = '20px Helvetica, Arial, sans-serif'; x.fillText(`${dfull(d.date)} · puzzle #${d.n}`, W / 2, 98);
  x.fillStyle = '#e0c552'; x.font = 'bold 18px Helvetica, Arial, sans-serif'; x.fillText('WHAT THE LAB WOULD HAVE GUESSED vs THE REAL ANSWER', W / 2, 140);
  const col = { g: '#538d4e', y: '#b59f3b', n: '#3a3a3c' }, x0 = (W - (5 * T + 4 * G)) / 2;
  const row = (w, f, y) => { [...w.toUpperCase()].forEach((ch, i) => { x.fillStyle = col[f[i]]; x.beginPath(); x.roundRect(x0 + i * (T + G), y, T, T, 8); x.fill(); x.fillStyle = '#fff'; x.font = 'bold 30px Helvetica, Arial, sans-serif'; x.textAlign = 'center'; x.fillText(ch, x0 + i * (T + G) + T / 2, y + T / 2 + 11); }); };
  guesses.forEach(([w], i) => row(w, fb[i], 170 + i * (T + G))); row(d.answer, ['g', 'g', 'g', 'g', 'g'], 170 + guesses.length * (T + G) + 14);
  x.fillStyle = '#eceff4'; x.textAlign = 'center'; x.font = 'bold 24px Helvetica, Arial, sans-serif'; x.fillText(`The real answer ranked #${fmt(rank)} of ${fmt(d.pool)}`, W / 2, H - 70);
  x.fillStyle = '#8f9aab'; x.font = '16px Helvetica, Arial, sans-serif'; x.fillText('Replay with only the information available 2 days earlier. An independent hobby project, not affiliated with the NYT.', W / 2, H - 38);
  const a = document.createElement('a'); a.download = `nyawys-wordle-prediction-lab-${d.date}.png`; a.href = c.toDataURL('image/png'); a.click();
}
function calendarHtml() {
  const C = S.calendar; if (!C) return '';
  const names = ['Christmas', 'New Year', "Valentine's Day", 'Halloween', 'Thanksgiving'], wE = S.weights.live.joint.E || 0, no = S.next_occasion;
  return `<section id="calendar"><div class="sect-h"><h2>🎄 Does Wordle go festive?</h2><p>Randomness is real, so we tested it: what were the answers on Christmas, New Year and other occasions?</p></div><div class="card">
   <div class="scroll"><table><tr><th>Occasion</th><th style="text-align:left">Answers by year</th></tr>${names.filter(n => C.by_occasion[n]).map(n => `<tr><td>${n}</td><td style="text-align:left;white-space:normal">${C.by_occasion[n].map(r => `<span class="chip ${r.themed ? 'th' : ''}" title="${dlabel(r.date)}">${r.date.slice(0, 4)} ${r.answer.toUpperCase()}</span>`).join(' ')}</td></tr>`).join('')}</table></div>
   <p style="margin:12px 0 4px">Across <b>${C.occasion_days}</b> festive days, <b>${C.themed_hits}</b> answers matched our hand-made theme lists; chance alone would give about <b>${C.expected_by_chance}</b>. Christmas answers so far: picky, extra, evoke, share, prism. Not very Christmassy.</p>
   <p class="small mut" style="margin:0">${C.caveat} <b>Current Calendar weight: ${wE}</b> ${wE === 0 ? '(no effect on forecasts)' : ''}. ${no ? `Next festive day: <b>${no.name}</b> on ${dlabel(no.date)} (${no.days} days away).` : ''}</p></div></section>`;
}
function explainHtml() {
  const M = S.mix, R = S.replay && S.replay.days; let same = null;
  if (R && R.length > 5) { let t = 0, k = 0; for (let i = 1; i < R.length; i++) { const a = new Set(R[i - 1].top.map(x => x[0])); t += R[i].top.filter(x => a.has(x[0])).length; k++; } same = (t / k).toFixed(0); }
  const seg = (c, p, n, lab, d) => `<div class="mixrow"><span class="dot" style="background:${c}"></span><b>${pct(p, 0)}</b><span>${lab}<small>${d} (${fmt(n)} words)</small></span></div>`;
  return `<div class="grid g2" style="margin-top:16px">
   <div class="card"><h3>What kind of word will it be?</h3>${M ? `<p class="small mut" style="margin:0 0 8px">This is the part the model can actually tell you. Over the last few months the answers have come from three groups:</p>
    <div class="mixbar"><i style="width:${M.p.orig * 100}%;background:#6fb868"></i><i style="width:${M.p.new * 100}%;background:#6aa6ff"></i><i style="width:${M.p.used * 100}%;background:#e0c552"></i></div>
    ${seg('#6fb868', M.p.orig, M.n.orig, 'A word from Wordle\'s original list that was never used', 'the pile is shrinking')}
    ${seg('#6aa6ff', M.p.new, M.n.new, 'A newer, everyday word that is not on the original list', 'more and more common lately')}
    ${seg('#e0c552', M.p.used, M.n.used, 'A comeback: a word used before', 'almost always one last used 4+ years ago')}` : ''}</div>
   <div class="card"><h3>Why do the same guesses keep showing up?</h3><p style="margin:0 0 8px">Good question, and you are right to be suspicious. The model has no clue that is specific to a day. Wordle's editors do not follow a pattern we can see, so the best the model can say is: <i>"these are the unused words that look most like past answers."</i> That ranking only changes slowly, when a word gets used up.</p>
    <p class="small mut" style="margin:0">${same !== null ? `In the Time machine, <b style="color:#fff">${same} of the top 10</b> guesses are the same as the day before, on average. ` : ''}It also means each single guess has only about a 0.3% chance. If one of these words turns up, treat it as a lucky hit, not proof of skill. The real, measurable skill is in the <b>kind of word</b> on the left, and the Scoreboard tracks whether that holds up.</p></div></div>`;
}
function pmHtml() {
  const p = S.postmortem; return `<div class="card"><h3>Review · ${dlabel(p.date)}</h3><div style="display:flex;align-items:center;gap:12px;flex-wrap:wrap">${tiles(p.answer, 'sm', 'g')}<span>${rankBadge(p.rank, p.pool, p.in_pool)}</span><span class="small mut">model gave it ${pct(p.prob)}</span></div><ul class="clean small" style="color:#c3cad6">${p.points.map(x => `<li>${x}</li>`).join('')}</ul></div>`;
}
function metricsTable(M, label) {
  if (!M || !Object.keys(M).length) return '<p class="mut">Nothing scored yet.</p>';
  const rows = [...S.models, ...S.baselines], best = Math.max(...S.models.map(m => M[m].top10));
  return `<div class="scroll"><table><tr><th>Model</th><th>Exact #1</th><th>Top 3</th><th>Top 5</th><th>Top 10</th><th>Top 20</th><th>Avg rank</th><th>Chance given to truth</th><th>Better than random</th></tr>
  ${rows.map(m => { const x = M[m]; return `<tr class="${S.baselines.includes(m) ? 'base' : x.top10 === best ? 'best' : ''}"><td><i class="cellbar" style="width:10px;background:${COL[m]}"></i>${L(m)}</td><td>${pct(x.top1, 1)}</td><td>${pct(x.top3, 1)}</td><td>${pct(x.top5, 1)}</td><td><span class="cellbar" style="width:${x.top10 / Math.max(best, .001) * 40}px"></span>${pct(x.top10, 1)}</td><td>${pct(x.top20, 1)}</td><td>${fmt(Math.round(x.mean_rank))}</td><td>${pct(x.mean_prob, 2)}</td><td>${Math.exp(x.skill_vs_random).toFixed(1)}×</td></tr>`; }).join('')}</table></div>`;
}
function scoreboardHtml() {
  const bt = S.backtest, lv = S.live;
  return `<section id="scoreboard"><div class="sect-h"><h2>🏆 Scoreboard</h2><p>Where did the real answer rank among all candidates? Lower is better.</p></div>
  <div class="card"><div style="display:flex;gap:12px;flex-wrap:wrap;align-items:center;margin-bottom:10px"><div class="tabs" id="sbtabs"><button data-m="live" class="${mode === 'live' ? 'on' : ''}">Live record (locked forecasts)</button><button data-m="backtest" class="${mode === 'backtest' ? 'on' : ''}">Backtest (replayed history)</button></div></div>
   <div id="sbbody"></div></div>
   <div class="card" style="margin-top:16px"><h3>Can it tell the KIND of word? (the part with real skill)</h3><div id="kindbody"></div></div>
   <div class="grid g2" style="margin-top:16px"><div class="card"><h3>Skill over time (backtest)</h3><p class="small mut" style="margin:0 0 6px">Running total of how much more probability each model gave the true answer than a random guess would. Rising = learning something real. Flat = nothing beyond chance.</p><div id="chSkill"></div></div>
   <div class="card"><h3>Where the real answer lands (backtest)</h3><p class="small mut" style="margin:0 0 6px">Share of days the true answer ranked in each band, for the Combined model vs. a random guess.</p><div id="chRank"></div></div></div>
   <div class="grid g2" style="margin-top:16px"><div class="card"><h3>Top-10 hit rate, rolling 90 days (backtest)</h3><div id="chRoll"></div></div>
   <div class="card"><h3>By month (backtest, Combined model)</h3><div id="chMonth" class="scroll"></div></div></div></section>`;
}
function fillScoreboard() {
  const body = $('#sbbody');
  if (mode === 'live') {
    const lv = S.live; body.innerHTML = lv.days ? `<p class="small mut">${lv.days} locked forecasts scored since ${dlabel(lv.since)}. Small samples are noisy: treat anything under ~100 days as a hint, not a verdict.</p>` + metricsTable(lv.metrics) : `<div class="note">The live record starts when the first locked forecast has been played. It begins after midnight (Arizona time) following the first forecast day; until then, the backtest tab shows how the same models would have done on past days.</div>`;
  } else if (S.backtest) {
    const b = S.backtest; body.innerHTML = `<div class="note" style="margin-bottom:10px"><b>Replay, not live.</b> We re-ran the same models for every day from ${dlabel(b.oos_from)} to ${dlabel(b.oos_to)}, each time allowing only data from before that day (and a 2-day gap, like the real job). Model settings were tuned only on 2022–2024, so these ${fmt(S.backtest_days.length)} days were never seen during tuning. It is still an after-the-fact test, so expect the live record to look a little less rosy.</div>` + metricsTable(b.metrics_oos) + `<p class="small mut" style="margin:8px 0 0">${b.pool_note}. On ${pct(b.outside_pool_share_oos, 1)} of days the answer was a new word outside that list: no model can get those.</p>`;
  }
  $$('#sbtabs button').forEach(x => x.onclick = () => { mode = x.dataset.m; $$('#sbtabs button').forEach(y => y.classList.toggle('on', y === x)); fillScoreboard(); });
}
function kindFill() {
  const row = (lab, k) => k ? `<tr><td>${lab}</td><td>${fmt(k.days)}</td><td>${k.logloss.toFixed(3)}</td><td>${k.logloss_baseline.toFixed(3)}</td><td><b style="color:${k.logloss < k.logloss_baseline ? 'var(--gb)' : 'var(--red)'}">${((1 - k.logloss / k.logloss_baseline) * 100).toFixed(0)}%</b></td></tr>` : '';
  const b = S.backtest && S.backtest.kind_oos, lv = S.live.kind;
  $('#kindbody').innerHTML = `<p class="small mut" style="margin:0 0 8px">Every day the model also states how likely the answer is to be (1) a never-used word from the original list, (2) a newer word, or (3) a comeback. We score that like a weather forecast (log-loss: lower is better) against a plain baseline, "just use the last year's average mix".</p>
   <table><tr><th>Period</th><th>Days</th><th>Our log-loss</th><th>Baseline</th><th>Better by</th></tr>${row('Replay (2025 → now)', b)}${row('Live (locked in advance)', lv)}</table>
   <p class="small mut" style="margin:8px 0 0">${b ? `In the replay, ${pct(b.actual_share.orig, 0)} of answers were original-list words, ${pct(b.actual_share.new, 0)} newer words and ${pct(b.actual_share.used, 0)} comebacks. ` : ''}${lv ? '' : 'Live numbers appear after the first scored day. '}A small edge here is normal: the mix shifts slowly, so a good guess is "about the same as lately, a bit more new words each month".</p>`;
}
function chartsFill() {
  const D = S.backtest_days; if (!D.length) return;
  const xs = D.map(d => d.date), cum = m => { let c = 0; return D.map(d => c += d.lp[m] - d.lp.random); };
  lineChart($('#chSkill'), xs, S.models.concat(['unused']).map(m => ({ n: L(m), c: COL[m], v: cum(m), d: m === 'unused', w: m === 'combined' ? 3 : 1.8 })), { zero: true, fy: v => v.toFixed(0) });
  const bins = [[1, 1, '#1'], [2, 3, '2–3'], [4, 10, '4–10'], [11, 20, '11–20'], [21, 50, '21–50'], [51, 100, '51–100'], [101, 300, '101–300'], [301, 1e9, '300+']];
  const cnt = m => bins.map(([a, b]) => D.filter(d => d.ranks[m] >= a && d.ranks[m] <= b).length / D.length);
  const avgPool = D.reduce((s, d) => s + (d.ranks.random ? 0 : 0), 0);
  barChart($('#chRank'), bins.map(b => b[2]), [{ n: 'Combined', c: COL.combined, v: cnt('combined') }, { n: 'Unused words', c: COL.unused, v: cnt('unused') }, { n: 'Random', c: COL.random, v: cnt('random') }], { fy: v => (v * 100).toFixed(0) + '%', max: 1 });
  const roll = m => D.map((_, i) => i < 89 ? null : D.slice(i - 89, i + 1).filter(d => d.ranks[m] <= 10).length / 90 * 100);
  lineChart($('#chRoll'), xs, ['combined', 'historical', 'language', 'pattern', 'unused', 'random'].map(m => ({ n: L(m), c: COL[m], v: roll(m), w: m === 'combined' ? 3 : 1.6, d: m === 'random' })), { fy: v => v.toFixed(0) + '%', min: 0 });
  const by = {}; D.forEach(d => { const k = d.date.slice(0, 7); (by[k] = by[k] || []).push(d); });
  $('#chMonth').innerHTML = `<table><tr><th>Month</th><th>Days</th><th>Exact</th><th>Top 10</th><th>Avg rank</th><th>vs random</th></tr>${Object.keys(by).reverse().map(k => { const v = by[k]; return `<tr><td>${k}</td><td>${v.length}</td><td>${pct(v.filter(d => d.ranks.combined === 1).length / v.length, 0)}</td><td>${pct(v.filter(d => d.ranks.combined <= 10).length / v.length, 0)}</td><td>${fmt(Math.round(v.reduce((s, d) => s + d.ranks.combined, 0) / v.length))}</td><td>${Math.exp(v.reduce((s, d) => s + d.lp.combined - d.lp.random, 0) / v.length).toFixed(1)}×</td></tr>`; }).join('')}</table>`;
}
function historyHtml() {
  return `<section id="history"><div class="sect-h"><h2>📜 Prediction history</h2><p>Every forecast the lab has locked, next to what actually happened.</p></div><div class="card">
   <div class="tabs" id="hbtabs" style="margin-bottom:10px"><button data-m="live" class="${hmode === 'live' ? 'on' : ''}">Live (locked in advance)</button><button data-m="backtest" class="${hmode === 'backtest' ? 'on' : ''}">Replayed (last 40 days, not live)</button></div><div id="hbody" class="scroll"></div></div></section>`;
}
function fillHistory() {
  const b = $('#hbody');
  if (hmode === 'live') {
    const R = S.live.recent; b.innerHTML = R.length ? `<table><tr><th>Date</th><th>Locked top 10 (Combined)</th><th>Actual</th><th>Result</th><th>Chance given</th></tr>${R.map(r => `<tr><td>${dlabel(r.date)}<br><span class="small mut">#${fmt(r.n)}</span></td><td style="white-space:normal;text-align:left">${(r.top10 || r.top5).map(x => `<span class="small" style="margin-right:8px;${x[0] === r.answer ? 'color:var(--gb);font-weight:800' : ''}">${x[0].toUpperCase()} ${pct(x[1], 1)}</span>`).join('')}</td><td>${tiles(r.answer, 'sm', 'g')}</td><td>${rankBadge(r.ranks.combined, r.pool, r.in_pool)}</td><td>${pct(Math.exp(r.lp.combined), 2)}</td></tr>`).join('')}</table>` : '<p class="mut">No scored forecasts yet. The first appears after midnight (Arizona time) following the first forecast day.</p>';
  } else {
    const R = S.backtest_days.slice(-40).reverse(); b.innerHTML = `<p class="small mut">Replayed with data available at the time. Not locked in advance.</p><table><tr><th>Date</th><th>Actual</th><th>Combined</th><th>Unused words</th><th>Random</th></tr>${R.map(r => `<tr><td>${dlabel(r.date)}</td><td>${tiles(r.answer, 'sm', 'g')}</td><td>${rankBadge(r.ranks.combined, 0, r.in_pool)}</td><td>#${fmt(Math.round(r.ranks.unused))}</td><td>#${fmt(Math.round(r.ranks.random))}</td></tr>`).join('')}</table>`;
  }
  $$('#hbtabs button').forEach(x => x.onclick = () => { hmode = x.dataset.m; $$('#hbtabs button').forEach(y => y.classList.toggle('on', y === x)); fillHistory(); });
}
function modelsHtml() {
  const w = S.weights.live.joint, cards = [
    ['Historical', 'historical', 'Learns what past answers look like: which letters in which positions, how many vowels, double letters. Recent years count more than old ones.'],
    ['Language', 'language', 'Looks only at how common a word is in everyday English. The editor tends to pick words people know.'],
    ['Pattern', 'pattern', 'Looks for habits in the run of answers: overlap with the last three answers, repeating a first or last letter, and whether harder or easier words fall on certain weekdays.'],
    ['Repeat', 'repeat', 'The base layer. Splits the odds between never-used original words, newer words and comebacks using the last month or so of answers. For comebacks it has learned that only words from the earliest puzzles have returned so far, and none twice.'],
    ['Combined', 'combined', `Repeat + a weighted blend of the three evidence models (Historical ×${w.A}, Language ×${w.B}, Pattern ×${w.C}). The weights are fit on past data only (${dlabel(S.weights.live.fit_from)} → ${dlabel(S.weights.live.fit_to)}) and re-fit monthly.`]];
  return `<section id="models"><div class="sect-h"><h2>🧪 The models</h2><p>Five forecasters compete. Two plain baselines keep them honest.</p></div><div class="grid g3">
  ${cards.map(c => `<div class="card mcard"><h4 style="color:${COL[c[1]]}">${c[0]}</h4><p>${c[2]}</p></div>`).join('')}
  <div class="card mcard"><h4 style="color:${COL.unused}">Baselines</h4><p><b>Random guess:</b> every candidate equally likely.<br><b>Unused words:</b> equal chance for every word never used before. A model has to beat <i>this</i> to claim it learned anything.</p></div></div></section>`;
}
function howHtml() {
  return `<section id="how"><div class="sect-h"><h2>🔒 How the experiment stays honest</h2></div><div class="grid g2">
   <div class="card"><h3>Every night, just after midnight Arizona time</h3><ol class="steps" style="padding:0;margin:0"><li><span>Read <b>yesterday's</b> answer from the public puzzle feed. Never today's, never tomorrow's.</span></li><li><span>Score yesterday's locked forecast: where did the real answer rank?</span></li><li><span>Lock a new forecast for <b>tomorrow</b>, using answers through yesterday. A forecast already on file is never overwritten.</span></li><li><span>Rebuild this page. GitHub's commit history timestamps every lock.</span></li></ol></div>
   <div class="card"><h3>Ground rules</h3><ul class="clean"><li>The whole probability list is saved, not just the top guess, so we can ask <i>why</i> the answer ranked #17.</li><li>Replayed (backtest) results and live results are always shown separately.</li><li>Models never see the answer they are scored on, and have a 2-day information gap, like the real job.</li><li>Settings are re-fit only monthly, on past days, and a review never changes them on its own.</li><li>Some answers are new words outside our candidate list. Those count as misses.</li><li>Wordle's editors can change how they pick words at any time. If skill falls to zero, we will say so.</li></ul></div></div>
   <div class="note" style="margin-top:16px"><b>Reality check.</b> Wordle answers are chosen by human editors, so a big edge is unlikely. The interesting result is <i>how much</i> better than chance this can get, and whether it holds up. A "worse than random" week is a valid outcome and will be shown here too.</div></section>`;
}

/* ---------------------------------------------------------------- init */
async function init() {
  S = await (await fetch('data/state.json?t=' + Date.now())).json();
  $('#app').innerHTML = `<div id="tip" class="tip"></div>` + forecastHtml() + keyboardHtml() + machineHtml() + scoreboardHtml() + historyHtml() + calendarHtml() + modelsHtml() + howHtml();
  const PAL = ['#6fb868', '#e0c552', '#6aa6ff', '#ff7eb6', '#a98bff', '#ff9f6b', '#4fd0c8']; $$('.card').forEach((c, i) => c.style.setProperty('--ac', PAL[i % PAL.length]));
  fillScoreboard(); kindFill(); chartsFill(); fillHistory();
  if (S.replay && S.replay.days.length) { tmFill(); $('#tmprev').onclick = () => { tmI--; tmFill(); }; $('#tmnext').onclick = () => { tmI++; tmFill(); }; $('#tmsel').onchange = e => { tmI = +e.target.value; tmFill(); }; }
  const lk = $('#lk'); if (lk) lk.oninput = () => {
    const w = lk.value.toLowerCase().replace(/[^a-z]/g, ''), o = $('#lkout'), Lk = S.lookup; lk.value = w.toUpperCase(); if (w.length < 5) { o.textContent = 'Type any 5-letter word.'; return; }
    const i = Lk.words.indexOf(w), used = Lk.used.includes(w);
    o.innerHTML = i >= 0 ? `<b style="color:#fff">${pct(Lk.p[i], 2)}</b> chance · rank <b style="color:#fff">#${i + 1}</b> of ${fmt(Lk.pool)}${used ? ' · already a past answer' : ''}` : used ? 'Already a past answer: the model gives it a very small chance.' : 'Not in the top 1,500 (under ' + pct(Lk.p[Lk.p.length - 1], 3) + ')' + ' or not on the candidate list.';
  };
  setInterval(() => { const c = $('#cd'); if (c) c.textContent = countdown(); }, 1000);
}
init().catch(e => { $('#app').innerHTML = `<div class="card"><h3>Could not load data</h3><p>${e}</p></div>`; });
