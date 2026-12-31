/* The Keep: Home, the menu, the House view, sections, to-dos and search. app.js passes in its data as ctx.
   Everything from a person's apps goes through esc() before it reaches the page. */
window.PVHome = function (ctx) {
'use strict';
const $ = id => document.getElementById(id), esc = ctx.esc;
const svg = d => `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const GROUPS = [
  ['Maintenance', [[/house|home/i, '<path d="M4 20V4h16v16zM4 12h8M12 4v4M12 12v3M12 19v1M12 12h4"/>'], [/maint|vehicle|garage|\bcar\b/i, '<path d="M4 16v-3.500l2-5h12l2 5V16zM4 12.500h16"/><circle cx="7.500" cy="17" r="1.800"/><circle cx="16.500" cy="17" r="1.800"/>']]],
  ['Money', [[/ledger|budget|money/i, '<path d="M6 4h13v16H6zM6 4a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2M10 9h5M10 13h5"/>'], [/\btax/i, '<path d="M6 3.500h12v17l-3-2-3 2-3-2-3 2zM9.500 14.500l5-6"/>']]],
  ['Planning', [[/\bpto\b|time off/i, '<path d="M4 8h16v11H4zM9 8V5h6v3M8 8v11M16 8v11"/>'], [/travel|\btrips?\b/i, '<path d="M12 20.500s6.500-6 6.500-11a6.500 6.500 0 0 0-13 0c0 5 6.500 11 6.500 11z"/><circle cx="12" cy="9.500" r="2.300"/>']]],
  ['Health and learning', [[/health|food|meal/i, '<path d="M12 8c-2-2-7-1.500-7 4 0 4 3 8 5 8 1 0 1.300-.6 2-.6s1 .6 2 .6c2 0 5-4 5-8 0-5.500-5-6-7-4zM12 8c0-2 1-4 3-4.500"/>'], [/language/i, '<path d="M4 5h16v11h-9l-4 4v-4H4zM8 9h8M8 12h5"/>']]],
  ['Pleasure', [[/book/i, '<path d="M12 6.500C10 5 7 4.500 3.500 5v13c3.500-.5 6.500 0 8.500 1.500 2-1.500 5-2 8.500-1.500V5C17 4.500 14 5 12 6.500zM12 6.500v13"/>'], [/backlog|game/i, '<path d="M7 8h10a4 4 0 0 1 4 4.500l-.6 3.500a2.300 2.300 0 0 1-4 1L15 15.500H9L7.600 17a2.300 2.300 0 0 1-4-1L3 12.500A4 4 0 0 1 7 8zM8 10.500v3M6.500 12h3"/>']]],
  ['Collections', [[/\bcoins?\b/i, '<circle cx="12" cy="12" r="8.500"/><path d="M14.500 9a3.500 3.500 0 1 0 0 6"/>']]]
];
const OTHER = '<path d="M5 4h14v16H5zM9 9h6M9 13h6"/>';
const NAMES = [[/house/i, 'House'], [/maint/i, 'Cars'], [/ledger/i, 'Budget'], [/\btax/i, 'Taxes'], [/\bpto\b/i, 'Time off'], [/book/i, 'Books'], [/backlog/i, 'Games'], [/\bcoins?\b/i, 'Coins']];
/* what a section is called in The Keep. The app keeps its own name everywhere else */
const short = t => { if(!/^a better\s/i.test(t)) return t; const n = NAMES.find(x => x[0].test(t)); return n ? n[1] : t.replace(/^a better\s+/i, '').replace(/\s+tracker$/i, '') || t; };
function place(a){ for(let g = 0; g < GROUPS.length; g++) for(let i = 0; i < GROUPS[g][1].length; i++) if(GROUPS[g][1][i][0].test(a.title)) return [g, i, GROUPS[g][1][i][1]]; return [GROUPS.length, 0, OTHER]; }
const glyph = a => svg(place(a)[2]);
/* categories: a built-in guess from the app's name, unless this person moved the app */
const catOf = a => (ctx.prefs.cats || {})[a.id] || (GROUPS[place(a)[0]] || ['Other'])[0];
/* every area has its own color, used for the same thing everywhere: menu, Home, lists and inside its sections */
const AREA = ['home', 'money', 'plan', 'health', 'fun', 'collect'], areaOf = a => (a && AREA[GROUPS.findIndex(g => g[0] === catOf(a))]) || 'other';
const rank = c => { const i = GROUPS.findIndex(g => g[0] === c); return i >= 0 ? i : c === 'Other' ? 99 : 50; };
function grouped(list){
  const M = new Map(); for(const a of list){ const c = catOf(a); if(!M.has(c)) M.set(c, []); M.get(c).push(a); }
  return [...M].sort((x, y) => rank(x[0]) - rank(y[0]) || x[0].localeCompare(y[0]));
}
const inPlace = (a, b) => { const x = place(a), y = place(b); return x[0] - y[0] || x[1] - y[1]; };
const appOf = id => ctx.apps.find(a => a.id === id);

/* ---------- dates: YYYY-MM-DD in this person's own time zone ---------- */
const ymd = d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0');
const parse = s => new Date(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10)), okDay = s => /^\d{4}-\d\d-\d\d$/.test(s || '') && ymd(parse(s)) === s;
const plus = (s, n) => { const d = parse(s); d.setDate(d.getDate() + n); return ymd(d); };
const gap = (a, b) => Math.round((Date.UTC(+b.slice(0, 4), +b.slice(5, 7) - 1, +b.slice(8, 10)) - Date.UTC(+a.slice(0, 4), +a.slice(5, 7) - 1, +a.slice(8, 10))) / 864e5);
const fmt = (s, o) => parse(s).toLocaleDateString(undefined, o);
/* next date after doing a repeating job; the same rule the trackers use */
function nextDue(s, n, unit){
  if(unit === 'days' || unit === 'weeks') return plus(s, n * (unit === 'weeks' ? 7 : 1));
  const d = parse(s), r = new Date(d.getFullYear(), d.getMonth() + n * (unit === 'years' ? 12 : 1), 1);
  r.setDate(Math.min(d.getDate(), new Date(r.getFullYear(), r.getMonth() + 1, 0).getDate())); return ymd(r);
}
function whenText(due, today){ const n = gap(today, due); return n < 0 ? (-n) + (n === -1 ? ' day late' : ' days late') : n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : n < 7 ? fmt(due, {weekday:'long'}) : fmt(due, {month:'short', day:'numeric'}); }

/* ---------- what the apps share ---------- */
let calD = {connected:false, events:[], cals:[], updated:0, err:'', msg:''};
let hermes = {connected:false, tasks:[], projects:[], done:[], fired:[], updated:0}, shared = [], done = [], loaded = false, failed = false;
const TONE = {good:'good', late:'late'}, str = (v, n) => String(v == null ? '' : v).slice(0, n);
const upkeepLink = () => shared.find(s => s.name === 'house-upkeep');
function upkeep(today){
  const l = upkeepLink(), T = l && Array.isArray(l.data.tasks) ? l.data.tasks : [];
  return T.filter(t => t && typeof t.id === 'string' && okDay(t.due)).slice(0, 500).map(t => {
    const mine = done.filter(d => d.id === t.id && (!okDay(t.last) || d.date > t.last)).sort((a, b) => a.date < b.date ? -1 : 1), last = mine.at(-1);
    const n = Math.max(1, Math.min(999, parseInt(t.every, 10) || 1));
    return {id:t.id, title:str(t.title, 120) || 'House upkeep', app:l.app, tick:true, done:!!last && last.date === today, by:last && last.by, due:last ? (last.date === today ? today : nextDue(last.date, n, t.unit)) : t.due};
  });
}
const clockAt = at => new Date(at * 1000).toLocaleTimeString(undefined, {hour:'numeric', minute:'2-digit', hour12:ctx.hour12()});
function todos(){
  const today = ymd(new Date()), L = upkeep(today);
  for(const s of shared) if(s.name !== 'house-upkeep' && Array.isArray(s.data.todos)) for(const t of s.data.todos.slice(0, 100)) if(t && okDay(t.due) && !(t.info && t.due < today)) L.push({title:str(t.title, 120) || 'To do', due:t.due, app:s.app, info:t.info === true});   // info: a date to know about, nothing to do
  const isDone = (id, at) => hermes.done.some(x => x.id === id && x.at === at), H1 = (id, title, at) => { const due = ymd(new Date(at * 1000)), dn = isDone(id, at); if(!dn || due === today) L.push({id, at, title, due, hermes:true, tick:true, done:dn, time:clockAt(at)}); };
  for(const x of hermes.fired) H1(x.id, x.title, x.at);
  /* reminders from Hermes' own list. A tick waits here until Hermes has taken it */
  { const now = ymd(new Date()), at = x => new Date(x.day + 'T' + x.time) / 1000, C = (x, due, done, wait) => L.push({id:'c' + x.id, cid:x.id, occ:x.occ, title:x.title, due, at:at(x), time:clockAt(at(x)), tick:true, done, sub:x.kind + (wait ? ', telling Hermes' : done ? '' : ', ' + clockAt(at(x)))});
    for(const x of hermes.chores || []){ const w = (hermes.ticks || []).some(k => k.id === x.id && k.occ === x.occ); C(x, w ? now : x.day, w, w); }
    for(const x of hermes.chores_done || []) if(ymd(new Date(x.at * 1000)) === now) C(x, now, true, false); }
  for(const x of hermes.tasks) if(x.todo && x.next && !x.paused) H1(x.id, x.title, x.next);
  return L.sort((a, b) => a.due < b.due ? -1 : a.due > b.due ? 1 : a.title.localeCompare(b.title));
}

/* calendar: every day an event touches, in this device's time zone. An all-day event's end is the day after its last day */
function evDays(from, to){
  const L = [], at = v => typeof v === 'number' ? new Date(v * 1000) : new Date(v);
  for(const e of calD.events){ let a, b, t0 = 0, t1 = 0;
    if(e.day){ a = e.start; b = e.end > e.start ? plus(e.end, -1) : e.start; }
    else { const s = at(e.start), n = at(e.end); if(isNaN(s) || isNaN(n)) continue; t0 = s / 1000; t1 = n / 1000; a = ymd(s); b = ymd(n > s ? new Date(n - 1000) : s); }
    if(!okDay(a) || !okDay(b)) continue;
    for(let d = a < from ? from : a; d <= b && d <= to; d = plus(d, 1)) L.push({e, d, t0, t1, first:d === a, last:d === b}); }
  return L.sort((x, y) => x.d < y.d ? -1 : x.d > y.d ? 1 : (x.e.day || !x.first ? 0 : x.t0) - (y.e.day || !y.first ? 0 : y.t0));
}
const evTime = x => x.e.day || (!x.first && !x.last) ? 'All day' : !x.first ? 'Until ' + clockAt(x.t1) : x.last && x.t1 > x.t0 ? clockAt(x.t0) + ' – ' + clockAt(x.t1) : clockAt(x.t0);
const upcoming = days => { const today = ymd(new Date()), now = Date.now() / 1000; return evDays(today, plus(today, days)).filter(x => x.e.day || x.t1 > now || (x.t1 === x.t0 && x.t0 > now - 900)); };
function calRefresh(){
  if(!calD.connected || calD.err === 'auth' || Date.now() / 1000 - calD.updated < 600) return;
  ctx.api('/api/calendar/refresh', {method:'POST', json:{}}).then(r => { calD = r; draw(); }, () => {});   // keep showing what we have
}

/* one number from an app. Numbers that only hold for a day or a month say so once they're out of date, instead of showing old values */
function items(s){
  const today = ymd(new Date()), a = appOf(s.app), nm = a ? short(a.title) : 'the app';
  return (Array.isArray(s.data.items) ? s.data.items : []).filter(i => i && /^[a-z0-9._-]{1,40}$/.test(i.id || '')).slice(0, 12).map(i => {
    const old = okDay(i.until) && i.until < today, n = +i.pct;
    return {id:i.id, label:str(i.label, 60) || 'Number', value:old ? '–' : str(i.value, 14), unit:old ? '' : str(i.unit, 10), note:old ? 'Open ' + nm + ' to update' : str(i.note, 80), tone:old ? '' : TONE[i.tone] || '', pct:!old && i.pct != null && isFinite(n) ? Math.max(0, Math.min(100, n)) : null};
  });
}
function chartOf(s){
  const c = s.data.chart, P = c && Array.isArray(c.points) ? c.points.slice(0, 366).map(Number) : []; if(P.length < 1 || P.some(p => !isFinite(p)) || (okDay(c.until) && c.until < ymd(new Date()))) return null;
  const days = Math.max(P.length, Math.min(366, +c.days || P.length)), goal = Math.max(0, +c.goal || 0), top = Math.max(goal, ...P, 1); return {c, P, days, goal, top};
}
function chartCard(s){
  const h = chartOf(s); if(!h) return ''; const {c, P, days, goal, top} = h, X = i => (i + 1) / days * 300, Y = v => 60 - Math.max(0, v) / top * 56, p = P.map((v, i) => `${i ? 'L' : 'M'}${X(i).toFixed(1)} ${Y(v).toFixed(1)}`).join('');
  return `<div class="kc"><button type="button" class="k klink" data-open="${s.app}"><span>${esc(str(c.label, 40))}</span><span>${esc(str(c.value, 40))}</span></button><svg class="chart" viewBox="0 0 300 62" preserveAspectRatio="none" role="img" aria-label="${esc(str(c.note, 80))}">${goal ? `<path d="M0 60L300 ${Y(goal).toFixed(1)}" stroke="var(--muted)" stroke-dasharray="3 4" vector-effect="non-scaling-stroke" fill="none"/>` : ''}<path d="${p}L${X(P.length - 1).toFixed(1)} 62L${X(0).toFixed(1)} 62Z" fill="var(--good)" opacity=".13"/><path d="${p}" stroke="var(--good)" stroke-width="2" vector-effect="non-scaling-stroke" fill="none"/></svg><span class="d ${TONE[c.tone] || ''}">${esc(str(c.note, 80))}</span></div>`;
}

/* the wishlist: what's worth buying after the last weekly price check. The budget app decides; this only shows it */
const wishOf = s => { const w = s.data.wish; return w && typeof w === 'object' && Array.isArray(w.buy) && w.total > 0 ? w : null; };
function wishCard(s){
  const w = wishOf(s), at = okDay(w.at) ? w.at : '', old = at && gap(at, ymd(new Date())) > 10, B = old || !at ? [] : w.buy.slice(0, 5).filter(x => x && typeof x === 'object'), n = B.length + (B.length ? +w.more || 0 : 0), wait = Math.max(0, +w.wait || 0), pick = Math.max(0, +w.pick || 0), miss = Math.max(0, w.total - w.priced - wait - pick) || 0;
  const head = !at ? 'Waiting for prices' : old ? 'Prices are out of date' : n ? n + ' worth buying now' : 'Nothing to buy yet';
  return `<div class="kc wish" data-area="money"><div class="top"><h2>Wishlist</h2>${at ? `<span class="soft small">Checked ${esc(fmt(at, {month:'short', day:'numeric'}))}</span>` : ''}</div><p class="whead ${n ? 'good' : ''}">${head}</p>`
    + B.map(x => `<div class="nrow"><div><span>${esc(str(x.title, 120))}${x.used ? ', used' : ''}</span><span class="soft small">${esc(str(x.why, 120))}</span></div><b>${esc(str(x.price, 14))}</b></div>`).join('')
    + (!at ? '<p class="soft small">Hermes checks prices once a week.</p>' : old ? '<p class="soft small">The weekly price check hasn’t reported in over 10 days.</p>' : `${w.over > 0 ? `<p class="soft small">${+w.over} more at a good price, but over what’s left to spend this year.</p>` : ''}${miss ? `<p class="soft small">No price found for ${+miss} of ${+w.total}. Adding a link helps.</p>` : ''}${pick ? `<p class="soft small">${pick} ${pick === 1 ? 'needs' : 'need'} you to pick the right product.</p>` : ''}${wait ? `<p class="soft small">${wait} waiting for a first check.</p>` : ''}`)
    + `<button type="button" class="linkish" data-wishgo="${s.app}">Open Wishlist</button></div>`;
}

/* ---------- cards ---------- */
const kc = (attr, k, v, d, tone, area, ico, pct) => `<button type="button" class="kc" ${area ? `data-area="${area}" ` : ''}${attr}><span class="k"><span>${esc(k)}</span>${ico || ''}</span><span class="v">${v}</span><span class="d ${tone || ''}">${esc(d)}</span>${pct == null ? '' : `<span class="kbar" aria-hidden="true"><i style="width:${Math.round(pct)}%"></i></span>`}</button>`;
const I = {cal:svg('<path d="M4 6h16v14H4zM4 10.500h16M8 3.500V7M16 3.500V7"/>'), todo:svg('<path d="M4 7l1.500 1.500L8 6M4 13l1.500 1.500L8 12M4 19l1.500 1.500L8 18M12 7h8M12 13h8M12 19h8"/>'), sun:svg('<circle cx="12" cy="12" r="4"/><path d="M12 3v2M12 19v2M3 12h2M19 12h2M5.600 5.600 7 7M17 17l1.400 1.400M5.600 18.400 7 17M17 7l1.400-1.400"/>')};
function cardList(){
  const today = ymd(new Date()), all = todos(), cal = all.filter(t => !t.done), open = cal.filter(t => !t.info), now = open.filter(t => t.due <= today), late = open.filter(t => t.due < today), up = upkeep(today).filter(t => !t.done), upNow = up.filter(t => t.due <= today).length, upNext = up.sort((a, b) => a.due < b.due ? -1 : 1)[0], U = ctx.dash.updates, w = ctx.wx, src = shared.length > 0 || hermes.connected, evs = upcoming(6), dayDone = all.filter(t => t.done && !t.info).length, dayAll = dayDone + now.length;
  const deg = n => n == null ? '–' : Math.round(n) + '°', clock = s => s ? new Date(s).toLocaleTimeString(undefined, {hour:'numeric', minute:'2-digit', hour12:ctx.hour12()}) : '–';
  const upAttr = `data-open="${upkeepLink() ? upkeepLink().app : (ctx.apps.find(isHouse) || {}).id || ''}"`, C = [
    {id:'todo', size:'s', name:'To do today', draw:() => kc('data-tabto="planner"', 'To do today', src ? now.length : '–', !src ? 'Nothing added yet' : late.length ? late.length + ' late' : now.length ? 'Nothing late' : 'All done', !src ? '' : late.length ? 'late' : 'good', 'plan', I.todo, dayAll ? dayDone / dayAll * 100 : null)},
    {id:'upkeep', size:'s', name:'House upkeep', draw:() => kc(upAttr, 'House upkeep', upkeepLink() ? upNow + ' <small>due</small>' : '–', !upkeepLink() ? 'Not connected yet' : upNext ? (upNow ? upNext.title : 'Next: ' + whenText(upNext.due, today)) : 'No jobs yet', '', 'home', upkeepLink() && appOf(upkeepLink().app) ? glyph(appOf(upkeepLink().app)) : '')},
    {id:'weather', size:'s', name:'Temperature', draw:() => kc('data-wx', 'Outside', w ? deg(w.temp) : '–', w ? `High ${deg(w.hi)}, low ${deg(w.lo)}` : 'Tap to add your location', '', 'plan', I.sun)},
    {id:'saved', size:'s', name:'Saved data', draw:() => kc('data-tabto="account"', 'Saved data', ctx.size(ctx.dash.used).replace(/ (.+)/, ' <small>$1</small>'), 'On your own server')}
  ];
  if(calD.connected){ const x = upcoming(13)[0]; C.push({id:'event', size:'s', name:'Next event', draw:() => kc('data-tabto="planner"', 'Next event', x ? esc(x.e.day || !x.first ? whenText(x.d, today) : clockAt(x.t0)) : 'None', x ? (x.e.day || !x.first || x.d === today ? '' : whenText(x.d, today) + ': ') + x.e.title : 'Next two weeks', '', 'plan', I.cal)}); }
  if(ctx.me && ctx.me.is_admin) C.push({id:'updates', size:'s', name:'App updates', draw:() => kc('data-tabto="updates"', 'App updates', ctx.dash.upErr || !U || !U.connected ? '–' : U.n, ctx.dash.upErr ? 'Couldn’t check' : !U ? 'Checking' : U.alert ? 'GitHub token needs renewing' : !U.connected ? 'Not set up' : U.n ? 'Ready to install' : 'Everything is current', U && U.alert ? 'late' : '')});
  for(const s of shared){ const a = appOf(s.app), nm = a ? short(a.title) : ''; if(!a) continue;
    for(const x of items(s)) C.push({id:'x:' + s.name + ':' + x.id, size:'s', name:nm + ': ' + x.label, draw:() => kc(`data-open="${s.app}"`, x.label, esc(x.value) + (x.unit ? ` <small>${esc(x.unit)}</small>` : ''), x.note, x.tone, areaOf(a), glyph(a), x.pct)});
    if(payOf(s)) C.push({id:'x:' + s.name + ':pay', size:'l', name:nm + ': Before payday', draw:() => payCard(s)});
    if(wishOf(s)) C.push({id:'x:' + s.name + ':wish', size:'l', name:nm + ': Wishlist', draw:() => wishCard(s)});
    if(chartOf(s)) C.push({id:'x:' + s.name + ':chart', size:'l', name:nm + ': ' + str(s.data.chart.label, 40), draw:() => chartCard(s)}); }
  C.push({id:'week', size:'l', name:'Week ahead', draw:() => { const D = [0, 1, 2, 3, 4, 5, 6].map(i => plus(today, i)), n = cal.find(t => t.due > today && t.due <= D[6]), ev = evs[0], cap = ev && (!n || ev.d <= n.due) ? whenText(ev.d, today) + (ev.e.day ? '' : ', ' + evTime(ev).split(' – ')[0]) + ': ' + ev.e.title : n ? whenText(n.due, today) + ': ' + n.title : '';
      return `<div class="kc"><span class="k">Week ahead</span><div class="wk">${D.map((d, i) => { const c = cal.filter(t => i ? t.due === d : t.due <= d).length + evs.filter(x => x.d === d).length; return `<div class="${i ? '' : 'now'}" title="${c ? c + ' on this day' : 'Nothing due'}">${fmt(d, {weekday:'short'})}<b>${+d.slice(8)}</b><i class="${c ? 'on' : ''}"></i></div>`; }).join('')}</div><span class="d">${cap ? esc(cap) : src || calD.connected ? 'Nothing else due this week' : 'Fills in as you use The Keep'}</span></div>`; }},
    {id:'recent', size:'l', name:'Recently opened', draw:() => { const R = ctx.apps.filter(a => a.last_open).sort((a, b) => b.last_open - a.last_open).slice(0, 4); return `<div class="kc"><h2>Jump back in</h2>${R.length ? `<div class="rec">${R.map(a => `<a data-area="${areaOf(a)}" href="${esc(a.url)}">${glyph(a)}<span>${esc(short(a.title))}</span></a>`).join('')}</div>` : '<p class="d">Sections you open show up here.</p>'}</div>`; }},
    {id:'outside', size:'l', name:'Weather details', draw:() => `<div class="kc"><span class="k"><span>Weather</span>${w ? `<span>${esc(ctx.wxName(w))}</span>` : ''}</span>${w ? `<dl class="wxd"><div><dt>Feels like</dt><dd>${deg(w.feels)}</dd></div><div><dt>Wind</dt><dd>${w.wind == null ? '–' : Math.round(w.wind)} ${w.units === 'c' ? 'km/h' : 'mph'}</dd></div><div><dt>Rain</dt><dd>${w.rain == null ? '–' : Math.round(w.rain) + '%'}</dd></div><div><dt>Sunset</dt><dd>${clock(w.sunset)}</dd></div></dl>` : '<button type="button" class="btn" data-wx style="margin-top:14px">Add your location</button>'}</div>`});
  return C;
}
const LIMIT = {s:8, l:4};
const PICK = {s:['x:home-health:calories'], l:['x:home-ledger:pay', 'x:home-ledger:wish']};   // to-dos are in the header and the list, money is in the payday card, sections are in the menu
/* the wishlist card came later, so it joins cards someone had already picked, until they take it off */
const WISH = 'x:home-ledger:wish', NO_WISH = 'off:wish';
/* until this person picks their own cards: the first ones that have something to show */
function chosen(){
  const P = ctx.prefs.cards; if(Array.isArray(P)) return P.includes(WISH) || P.includes(NO_WISH) ? P : [...P, WISH];
  const has = i => i === 'event' ? calD.connected : i === 'recent' ? ctx.apps.some(a => a.last_open) : i === 'outside' ? !!ctx.wx : i === 'upkeep' ? !!upkeepLink() : i === 'updates' ? !!(ctx.me && ctx.me.is_admin) : !i.startsWith('x:') || shared.some(s => i === 'x:' + s.name + ':chart' ? !!chartOf(s) : i === 'x:' + s.name + ':pay' ? !!payOf(s) : i === 'x:' + s.name + ':wish' ? !!wishOf(s) : items(s).some(x => i === 'x:' + s.name + ':' + x.id));
  return [...PICK.s.filter(has).slice(0, LIMIT.s), ...PICK.l.filter(has).slice(0, LIMIT.l)];
}
const shown = (C, z) => chosen().map(i => C.find(c => c.id === i)).filter(c => c && c.size === z).slice(0, LIMIT[z]);

/* ---------- lights, energy and cameras: a page beside the house, only once Home Assistant is connected ---------- */
const smart = window.PVSmart({api:ctx.api, esc, fail:ctx.fail, toast:ctx.toast, H:{}, box:$('smartP'), admin:() => !!(ctx.me && ctx.me.is_admin), visible:() => !!sec && view === 'lights' && !$('houseV').hidden, onmodel:() => {}});
const usage = window.PVUsage({api:ctx.api, prefs:() => ctx.prefs, savePrefs:ctx.savePrefs, esc, fail:ctx.fail, toast:ctx.toast, when:ctx.when, hour12:ctx.hour12, box:$('usageP')});
let haveLights = null; const askLights = () => ctx.api('/api/house').then(r => { const was = haveLights; haveLights = !!r.connected; if(was !== haveLights && sec && isHouse(sec) && view !== 'settings'){ if(!haveLights && view === 'lights') ctx.showTab('sec', sec.slug); else showViews(); } }, () => {});
const showViews = () => { $('secViews').classList.toggle('hidden', !isHouse(sec) || view === 'settings' || !haveLights); for(const b of $('secViews').children) b.setAttribute('aria-pressed', String(b.dataset.view === view)); };

/* ---------- sections: each one is an app in a frame. The last three stay open in the background so nothing is lost and switching is quick ---------- */
let sec = null, view = ''; const F = new Map();
const isHouse = a => place(a)[0] === 0 && place(a)[1] === 0, skin = () => document.documentElement.dataset.theme === 'day' ? 'light' : 'dark';
function dropFrame(id){ const f = F.get(id); if(f){ f.el.remove(); F.delete(id); } }
function section(arg){
  const [slug, v] = arg.split('/'), a = ctx.allApps.find(x => x.slug === slug); if(!a) return false;
  sec = a; view = v === 'settings' && optOf(a) ? v : isHouse(a) && v === 'lights' && haveLights !== false ? v : 'app'; showSection(); return true;
}
/* settings that belong to one section. They stay saved with that section; only the way in is here */
const OPTS = [[/house/i, 'Back up, restore, or add houses from a file'], [/maint/i, 'Back up and restore'], [/ledger/i, 'Bank sync, imports, categories and backup'], [/\btax/i, 'Backup, and what it does and doesn’t work out'], [/\bpto\b/i, 'Hours or days, length of a day off, import and backup'],
  [/health/i, 'Units, meals, warning colors, imports and backup'], [/language/i, 'Languages, activities, weekly plan and goals, backup'], [/book/i, 'Reading speed, categories, book lookups, import and backup'], [/backlog/i, 'Game lookups, missing art and backup']];
const optOf = a => /^a better\s/i.test(a.title) && (OPTS.find(o => o[0].test(a.title)) || [])[1] || '';
const optRow = a => `<a class="srow" data-area="${areaOf(a)}" href="#s/${esc(a.slug)}/settings">${glyph(a)}<span><b>${esc(short(a.title))}</b><span class="soft small">${esc(optOf(a))}</span></span></a>`;
function drawOpts(){ const L = ctx.allApps.filter(optOf).sort(inPlace); $('optP').innerHTML = L.map(optRow).join('') || '<p class="soft">Sections with settings of their own show up here.</p>'; }
window.addEventListener('message', e => { const f = sec && F.get(sec.id); if(!f || e.source !== f.el.contentWindow || !e.data || view === 'lights') return; const to = e.data.keepGo;   // only the section on screen may ask
  if((to === 'settings' && view !== 'settings' && optOf(sec)) || (to === 'section' && view === 'settings')) ctx.showTab('sec', sec.slug + (to === 'settings' ? '/settings' : '')); });
const tellSet = f => { if(f.el.contentWindow) f.el.contentWindow.postMessage({keepSet:f.set === true}, '*'); };
function newFrame(a){ const el = document.createElement('iframe'), f = {el, updated:a.updated}; el.title = short(a.title); el.allow = 'clipboard-write *; fullscreen *'; el.src = a.url + '?keep=' + skin(); f.up = new Promise(r => el.addEventListener('load', () => { tellSet(f); r(); })); $('frames').append(el); return f; }
/* Ask AI's changes: the section itself checks and saves them. This only carries the message, and only takes the answer from the frame it asked */
const asked = new Map(); let askNo = 0;
window.addEventListener('message', e => { const d = e.data && e.data.keepDid, w = d && asked.get(d.id); if(w && e.source === w.f.el.contentWindow){ asked.delete(d.id); clearTimeout(w.t); w.done(d); } });
async function doIn(id, msg){
  const a = ctx.allApps.find(x => x.id === id); if(!a) throw new Error('That section isn’t there any more.');
  if(fresh && fresh.id === id) endFresh();
  let f = F.get(id); if(f && f.updated !== a.updated){ dropFrame(id); f = null; }
  if(!f){ if(msg.mode === 'undo') throw new Error('It’s too late to undo that here. Open the section to change it back.'); f = newFrame(a); f.el.hidden = true; f.set = false; }
  F.delete(id); F.set(id, f); for(const k of [...F.keys()]) if(F.size > 3 && k !== id && !(sec && sec.id === k)) dropFrame(k);
  const n = 'k' + (++askNo) + Math.random().toString(36).slice(2), out = await new Promise((done, no) => { const t = setTimeout(() => { asked.delete(n); no(new Error('That section didn’t answer. Open it once, then try again.')); }, 30000); asked.set(n, {f, t, done}); f.up.then(() => f.el.contentWindow && f.el.contentWindow.postMessage({keepDo:Object.assign({}, msg, {id:n})}, '*')); });
  if(out.error){ if(/couldn’t save/.test(out.error)) dropFrame(id); throw new Error(out.error); }
  if(msg.mode === 'apply' || msg.mode === 'undo') setTimeout(load, 1200); return out;
}
function showSection(){
  const isSet = view === 'settings'; $('secBack').classList.toggle('hidden', !isSet);
  $('secName').textContent = short(sec.title) + (isSet ? ' settings' : ''); showViews(); if(isHouse(sec)) askLights();
  $('houseV').hidden = view !== 'lights'; $('frames').hidden = view === 'lights'; document.body.classList.toggle('framed', view !== 'lights');
  if(view !== 'lights'){
    if(fresh && fresh.id === sec.id) endFresh();
    let f = F.get(sec.id); if(f && f.updated !== sec.updated){ dropFrame(sec.id); f = null; }
    if(!f) f = newFrame(sec);
    if(f.set !== isSet){ f.set = isSet; tellSet(f); }
    F.delete(sec.id); F.set(sec.id, f); while(F.size > 3) dropFrame(F.keys().next().value);
    for(const [id, x] of F) x.el.hidden = id !== sec.id;
  }
  drawRail(); if(view === 'lights') setTimeout(() => smart.open());
}
/* iPhones can leave the page shifted after the keyboard closes or the app is reopened. In a section it always belongs at the top */
const settle = () => { const v = window.visualViewport; if(document.body.classList.contains('framed') && (window.scrollY || v && v.offsetTop) && !(v && (v.scale > 1.01 || v.height < innerHeight - 120))) window.scrollTo(0, 0); };
for(const e of ['pageshow', 'focus', 'orientationchange']) window.addEventListener(e, () => setTimeout(settle, 60)); document.addEventListener('visibilitychange', () => { if(!document.hidden) setTimeout(settle, 60); }); if(window.visualViewport) visualViewport.addEventListener('resize', () => setTimeout(settle, 60));
function closeSection(){ sec = null; document.body.classList.remove('framed'); for(const x of F.values()) x.el.hidden = true; }
$('secViews').onclick = e => { const b = e.target.closest('[data-view]'); if(b && sec) ctx.showTab('sec', sec.slug + (b.dataset.view === 'lights' ? '/lights' : '')); };

/* ---------- one list for Home: your calendar, reminders, chores, bills and dates together, so there's one place to check ---------- */
let pickDay = '', wholeWeek = false;
const evRow = (many, nm) => x => `<div class="item" data-area="plan"><span class="mark">${svg('<path d="M4 6h16v14H4zM4 10.500h16M8 3.500V7M16 3.500V7"/>')}</span><div><span class="t">${esc(x.e.title)}</span>${x.e.where || many ? `<span class="soft small">${esc([x.e.where, many ? nm(x.e.cal) : ''].filter(Boolean).join(', '))}</span>` : ''}</div><span class="w">${esc(evTime(x))}</span></div>`;
const tdRow = today => t => todoRow(t, today).replace(/<span class="w [^>]*>[^<]*<\/span><\/div>$/, `<span class="w ${!t.done && t.due < today ? 'late' : ''}">${t.done ? 'Done' : t.due < today ? whenText(t.due, today) : t.time ? esc(t.time) : ''}</span></div>`);
function drawAgenda(){
  const p = $('agP'), today = ymd(new Date()), back = parse(today).getDay(), start = plus(today, -back), D = Array.from({length:14}, (_, i) => plus(start, i)), end = D[13];
  if(pickDay && (pickDay < today || pickDay > end)) pickDay = '';
  const T = todos().filter(t => t.due <= end), late = T.filter(t => !t.done && t.due < today), E = evDays(today, end).filter(x => x.e.day || x.t1 * 1000 > Date.now() || x.d > today || x.t1 === x.t0), many = calD.cals.filter(c => c.on).length > 1, nm = id => (calD.cals.find(c => c.id === id) || {}).name || '';
  const on = d => [E.some(x => x.d === d), T.some(t => t.due === d && !t.done)], dots = d => [...new Set([...(on(d)[0] ? ['plan'] : []), ...T.filter(t => t.due === d && !t.done).map(todoArea)])].slice(0, 4), upto = pickDay || plus(today, 7);
  const grid = `<div class="mcal" role="group" aria-label="The next two weeks">${D.slice(0, 7).map(d => `<span class="soft small">${fmt(d, {weekday:'short'})}</span>`).join('')}${D.map(d => { const [e, t] = on(d), past = d < today; return `<button type="button" data-day="${d}"${past ? ' disabled' : ''} class="${d === today ? 'now' : ''}" aria-pressed="${pickDay === d}" aria-label="${esc(fmt(d, {weekday:'long', month:'long', day:'numeric'}))}${e ? ', has events' : ''}${t ? ', has things to do' : ''}">${+d.slice(8)}<i>${past ? '' : dots(d).map(x => `<b data-area="${x}"></b>`).join('')}</i></button>`; }).join('')}</div>`;
  const EVR = evRow(many, nm), TDR = tdRow(today);
  let count = 0, held = 0;   // the next few days first, so the list doesn't run far past the cards beside it
  const days = D.filter(d => d >= today && (pickDay ? d === pickDay : d <= upto)).map(d => {
    const ev = E.filter(x => x.d === d), td = T.filter(t => t.due === d), at = r => r.x ? (r.x.e.day || !r.x.first ? -1 : r.x.t0) : r.t.at || 0, rows = [...ev.map(x => ({x})), ...td.map(t => ({t}))].sort((a, b) => at(a) - at(b));
    if(!pickDay && !wholeWeek && d > today && count >= 6){ held += rows.length; return ''; } count += rows.length;
    return rows.length || pickDay || d === today ? `<h3 class="day">${esc(gap(today, d) < 2 ? whenText(d, today) + ', ' + fmt(d, {month:'short', day:'numeric'}) : fmt(d, {weekday:'long', month:'short', day:'numeric'}))}</h3>` + (rows.map(r => r.x ? EVR(r.x) : TDR(r.t)).join('') || '<p class="soft">Nothing planned.</p>') : ''; }).join('');
  const old = shared.map(s => ({a:appOf(s.app), s})).filter(o => o.a && Date.now() / 1000 - o.s.updated > 7 * 86400), stale = hermes.connected && hermes.updated && Date.now() / 1000 - hermes.updated > 3600;
  const warn = [calD.err ? (calD.err === 'auth' ? 'Your calendar needs connecting again in Settings.' : 'The calendar couldn’t update, so newer events may be missing.') : '', stale ? 'Hermes hasn’t sent reminders since ' + ctx.when(hermes.updated) + '.' : '', old.length ? 'Not updated in over a week: ' + old.map(o => short(o.a.title)).join(', ') + '.' : ''].filter(Boolean);
  p.innerHTML = `<div class="top"><h2>${pickDay ? 'One day' : 'Coming up'}</h2>${pickDay ? '<button type="button" class="linkish" data-day="">Show the week</button>' : '<button type="button" class="linkish" data-tabto="planner">Open Planner</button>'}</div>` + grid + (warn.length ? `<p class="small late">${esc(warn.join(' '))}</p>` : '')
    + (failed ? '<p class="soft">Couldn’t load this. Reload the page to try again.</p>' : !loaded ? '<p class="soft">Loading…</p>' : (late.length && !pickDay ? '<h3 class="day">Late</h3>' + late.map(TDR).join('') : '') + days + (held || (wholeWeek && !pickDay && count > 6) ? `<p class="agmore"><button type="button" class="btn small" data-week>${held ? 'Show the whole week, ' + held + ' more' : 'Show less'}</button></p>` : '')) + (loaded && !calD.connected ? '<p class="soft small hint">Your own events aren’t here yet. <button type="button" class="linkish" data-tabto="account">Connect your calendar</button></p>' : '');
}
/* what comes out of checking before the next paycheck, worked out by the budget app */
const payOf = s => { const p = s.data.payday; return p && typeof p === 'object' && Array.isArray(p.rows) && okDay(p.day) && okDay(p.until) && p.until >= ymd(new Date()) ? p : null; };
let payOpen = false; document.addEventListener('toggle', e => { if(e.target.classList && e.target.classList.contains('pdet')) payOpen = e.target.open; }, true);
function payCard(s){
  const p = payOf(s), today = ymd(new Date()), row = (a, b, c, l) => `<div class="prow"><span class="t">${a}</span><span>${b}</span><b class="${l ? 'late' : ''}">${c}</b></div>`;
  /* how today's balance splits: what stays, bills, and everyday spending */
  const num = v => { const t = String(v == null ? '' : v), n = parseFloat(t.replace(/[^\d.]/g, '')); return isFinite(n) ? (/^\s*[-−(]/.test(t) ? -n : n) : null; };
  const has = num(p.now), stay = num(p.left), day = p.every ? Math.abs(num(p.every) || 0) : 0, bills = has == null || stay == null ? null : has - stay - day;
  const cur = (/^[^\d\-−(]*/.exec(String(p.now || '').replace(/^\s*[-−(]/, '')) || [''])[0], amt = n => cur + Math.round(n).toLocaleString('en-US');
  const split = has > 0 && stay >= 0 && bills >= 0 && stay <= has ? `<div class="split" aria-hidden="true"><i class="s1" style="flex:${stay}"></i>${bills > 0 ? `<i class="s2" style="flex:${bills}"></i>` : ''}${day > 0 ? `<i class="s3" style="flex:${day}"></i>` : ''}</div><p class="skey soft small"><span><i class="s1"></i>Stays</span>${bills > 0 ? `<span><i class="s2"></i>Bills ${esc(amt(bills))}</span>` : ''}${day > 0 ? `<span><i class="s3"></i>Everyday, about ${esc(amt(day))}</span>` : ''}</p>` : '';
  const R = p.rows.slice(0, 14).filter(r => r && okDay(r.d)), app = short((appOf(s.app) || {title:'Budget'}).title);
  return `<div class="kc pay" data-area="money"><div class="top"><h2>Left by payday</h2><span class="soft small">${esc(whenText(p.day, today))}, ${esc(fmt(p.day, {month:'short', day:'numeric'}))}</span></div><p class="pbig ${TONE[p.tone] === 'late' ? 'late' : ''}">${esc(str(p.left, 14))}</p><p class="soft small">${esc(str(p.now, 14))} in ${esc(str(p.account, 40))} after pending${p.pay ? `, and ${esc(str(p.pay, 14))} comes in on payday` : ''}</p>${split}${p.note ? `<span class="d ${TONE[p.tone] || ''}">${esc(str(p.note, 60))}</span>` : ''}`
    + (R.length ? `<details class="pdet"${payOpen ? ' open' : ''}><summary>What comes out</summary>` + R.map(r => row(`${esc(str(r.title, 60))}<span class="soft small">${esc(whenText(r.d, today))}</span>`, esc(str(r.amount, 14)), esc(str(r.left, 14)), r.low)).join('') + (p.more > 0 ? `<p class="soft small">And ${+p.more} more</p>` : '') + '</details>' : '')
    + `<button type="button" class="linkish" data-open="${s.app}">Open ${esc(app)}</button></div>`;
}
/* numbers that belong to one day go out of date overnight. Open those sections out of sight, one at a time, so Home is right without visiting each one */
let fresh = null; const tried = new Map();
function refreshOld(){
  if(fresh || document.hidden || !loaded || $('tab-home').classList.contains('hidden')) return;
  const now = Date.now() / 1000, today = ymd(new Date()), s = shared.find(s => { const a = appOf(s.app); if(!a || F.has(a.id) || now - (tried.get(a.id) || 0) < 3600) return false; return ymd(new Date(s.updated * 1000)) < today || (s.data.payday && now - s.updated > 3 * 3600); }); if(!s) return;
  const a = appOf(s.app), el = document.createElement('iframe'), money = !!s.data.payday; tried.set(a.id, now); el.hidden = true; el.tabIndex = -1; el.setAttribute('aria-hidden', 'true'); el.src = a.url + '?keep=' + skin() + '&pv=1'; $('frames').append(el);
  fresh = {id:a.id, el, t:setTimeout(() => { endFresh(); load(); }, money ? 45000 : 6000)}; if(money) setTimeout(() => { if(fresh && fresh.id === a.id) load(); }, 5000);   // the budget app may be waiting for the bank
}
function endFresh(){ if(fresh){ clearTimeout(fresh.t); fresh.el.remove(); fresh = null; } }

/* ---------- the top of Home: the Keep under your own sky. Time of day, and weather if a location is set. A drawing, so it says nothing that isn't also in words ---------- */
const SKY = {
  night:['#0b1530', '#182a52', '#3a5486', '#22375f', '#182848', '#101c34', '#a9b6d0'], dawn:['#27447c', '#6f6c9c', '#ffc598', '#5c7196', '#41587f', '#2b3f62', '#fbe6d2'],
  day:['#1b5488', '#2f73a8', '#a8d2e6', '#5a9f86', '#3c8268', '#28644f', '#f6f1e4'], dusk:['#2a2c62', '#74426f', '#f2925c', '#69466f', '#483861', '#30294a', '#f3d2b8']};
let sceneWas = '';
function drawScene(){
  const box = $('scene'), w = ctx.wx, n = new Date(), m = n.getHours() * 60 + n.getMinutes(), mins = s => { const x = /T(\d\d):(\d\d)/.exec(s || ''); return x ? +x[1] * 60 + +x[2] : null; };
  const up = (w && mins(w.sunrise)) ?? 420, dn = (w && mins(w.sunset)) ?? 1080, part = m < up - 40 || m > dn + 45 ? 'night' : m < up + 45 ? 'dawn' : m > dn - 45 ? 'dusk' : 'day', c = w ? +w.code : 0;
  const snow = (c >= 71 && c <= 77) || c === 85 || c === 86, rain = !snow && c >= 51, grey = c === 3 || c >= 45, cloud = c >= 2, key = [part, c, Math.floor(m / 10)].join();
  if(key === sceneWas) return; sceneWas = key;
  const [s1, s2, s3, h1, h2, h3, wall] = SKY[part], lit = part !== 'day' || grey, t = Math.max(0, Math.min(1, (m - up) / Math.max(1, dn - up))), sx = 940 + t * 110, sy = 116 - Math.sin(t * Math.PI) * 42;
  const rnd = i => { const x = Math.sin(i * 127.1) * 43758.5453; return x - Math.floor(x); }, many = (k, f) => Array.from({length:k}, (_, i) => f(i)).join('');
  const puff = (x, y, s, o) => `<g transform="translate(${x} ${y}) scale(${s})" fill="${part === 'night' ? '#8fa3c8' : '#fff'}" opacity="${o}"><ellipse cx="0" cy="0" rx="34" ry="9"/><ellipse cx="-10" cy="-7" rx="15" ry="10"/><ellipse cx="9" cy="-10" rx="17" ry="13"/></g>`;
  const pine = (x, y, s) => `<path d="M${x} ${y - 26 * s}l${8 * s} ${15 * s}h-${4 * s}l${7 * s} ${11 * s}h-${22 * s}l${7 * s}-${11 * s}h-${4 * s}z" fill="${h3}"/>`, win = (x, y) => `<path d="M${x} ${y + 9}v-6a3 3 0 0 1 6 0v6z" fill="${lit ? '#ffc56b' : '#50636a'}"/>`;
  box.parentElement.style.background = `${grey ? 'linear-gradient(rgba(70,81,92,.66), rgba(70,81,92,.66)), ' : ''}${s1}`;   // on phones the sky carries on above the drawing
  box.innerHTML = `<svg viewBox="0 0 1200 180" preserveAspectRatio="xMaxYMax slice"><defs><linearGradient id="kSky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${s1}"/><stop offset=".55" stop-color="${s2}"/><stop offset="1" stop-color="${s3}"/></linearGradient><radialGradient id="kGlow"><stop offset="0" stop-color="#ffe3a8" stop-opacity=".75"/><stop offset="1" stop-color="#ffe3a8" stop-opacity="0"/></radialGradient></defs>
    <rect width="1200" height="180" fill="url(#kSky)"/>${part === 'night' && !grey ? many(70, i => `<circle cx="${(rnd(i + 1) * 1200).toFixed(0)}" cy="${(rnd(i + 99) * 112).toFixed(0)}" r="${(.5 + rnd(i + 7) * .9).toFixed(1)}" fill="#fff" opacity="${(.35 + rnd(i + 31) * .6).toFixed(2)}"/>`) : ''}
    ${grey ? '' : part === 'night' ? '<circle cx="985" cy="78" r="14" fill="#f3efdc"/><circle cx="991" cy="74" r="12" fill="' + s2 + '"/>' : `<circle cx="${sx.toFixed(0)}" cy="${sy.toFixed(0)}" r="46" fill="url(#kGlow)"/><circle cx="${sx.toFixed(0)}" cy="${sy.toFixed(0)}" r="13" fill="#ffe2a0"/>`}
    ${grey ? '<rect width="1200" height="180" fill="#46515c" opacity=".66"/>' : ''}${cloud ? puff(960, 84, 1, .5) + puff(1062, 70, .8, .4) + puff(720, 76, 1.200, .28) + puff(1160, 62, 1, .35) : puff(780, 80, .8, .14)}
    <path d="M0 138Q150 104 320 128T640 122T900 126T1200 104V180H0z" fill="${h1}"/><path d="M0 156Q190 126 400 148T820 142T1200 130V180H0z" fill="${h2}"/>
    <g fill="${wall}"><path d="M1082 78h9v6h8v-6h10v6h8v-6h9v58h-44z"/><path d="M1064 104h6v4h6v-4h6v32h-18zM1126 104h6v4h6v-4h6v32h-18z"/></g><path d="M1104 78V65" stroke="${wall}" stroke-width="1.600"/><path d="M1104 65l12 4-12 4z" fill="#f2ac52"/>
    ${win(1090, 93)}${win(1112, 93)}<path d="M1097 137v-13a7 7 0 0 1 14 0v13z" fill="${lit ? '#ffb347' : '#4b3a2a'}"/>
    <path d="M0 172Q240 146 520 164T960 150T1200 134V180H0z" fill="${h3}"/><path d="M1099 137q-6 14-46 20t-70 23h34q14-14 52-21t42-22z" fill="${lit ? '#f2ac52' : '#e6d3a8'}" opacity="${lit ? .5 : .75}"/>
    ${pine(1040, 150, .9)}${pine(1024, 155, .7)}${pine(1164, 146, 1)}${pine(1182, 150, .8)}${pine(700, 166, .7)}${pine(684, 168, .55)}
    ${rain ? '<g stroke="#cfe2f2" stroke-width="1.200" opacity=".5">' + many(90, i => { const x = rnd(i + 3) * 1200, y = rnd(i + 55) * 170; return `<path d="M${x.toFixed(0)} ${y.toFixed(0)}l-3 10"/>`; }) + '</g>' : ''}${snow ? '<g fill="#fff" opacity=".85">' + many(90, i => `<circle cx="${(560 + rnd(i + 3) * 640).toFixed(0)}" cy="${(rnd(i + 55) * 176).toFixed(0)}" r="${(1.200 + rnd(i) * 1.600).toFixed(1)}"/>`) + '</g>' : ''}</svg>`;
}
setInterval(() => { if(!document.hidden) drawScene(); }, 60000);
/* the one thing to know first */
function drawNext(){
  const today = ymd(new Date()), T = todos().filter(t => !t.done && !t.info), late = T.filter(t => t.due < today).length, now = T.filter(t => t.due === today).length, sec = Date.now() / 1000;
  const ev = upcoming(7).find(x => x.e.day || !x.first || x.t0 > sec), td = T.find(t => t.due > today || (t.due === today && t.at > sec)), useEv = ev && (!td || ev.d < td.due || (ev.d === td.due && (ev.e.day || !td.at || ev.t0 <= td.at)));
  const n = useEv ? [ev.e.title, ev.d, ev.e.day || !ev.first ? '' : clockAt(ev.t0)] : td ? [td.title, td.due, td.at ? clockAt(td.at) : ''] : null, on = n && (n[1] === today ? 'today' : gap(today, n[1]) === 1 ? 'tomorrow' : fmt(n[1], gap(today, n[1]) < 7 ? {weekday:'long'} : {month:'short', day:'numeric'}));
  $('nextUp').textContent = !loaded || failed || !(shared.length || hermes.connected || calD.connected) ? '' : (late ? late + (late === 1 ? ' thing is late. ' : ' things are late. ') : '') + (now ? now + (now === 1 ? ' thing' : ' things') + ' to do today. ' : late ? '' : 'Nothing due today. ') + (n ? 'Next up: ' + n[0] + ', ' + on + (n[2] ? ' at ' + n[2] : '') + '.' : '');
}

/* ---------- drawing ---------- */
function menuHTML(){
  const own = [['planner', 'Planner', '<path d="M4 6h16v14H4zM4 10.500h16M8 3.500V7M16 3.500V7M8.500 15.500l2 2 4-4"/>']];
  if(hermes.connected) own.push(['usage', 'AI usage', '<path d="M4 17a8 8 0 1 1 16 0M12 17l4-5.500"/>']);
  const G = grouped(ctx.apps); if(!G.some(g => g[0] === 'Planning')){ G.push(['Planning', []]); G.sort((x, y) => rank(x[0]) - rank(y[0]) || x[0].localeCompare(y[0])); }
  const cur = location.hash, on = h => cur === h ? ' class="on" aria-current="page"' : '';
  return G.map(([c, L]) => `<div class="set" role="group" aria-label="${esc(c)}"><span class="cat" aria-hidden="true">${esc(c)}</span>${c === 'Planning' ? own.map(o => `<a data-area="plan" href="#${o[0]}" data-tabto="${o[0]}"${on('#' + o[0])}>${svg(o[2])}<span>${o[1]}</span></a>`).join('') : ''}${L.sort(inPlace).map(a => `<a data-area="${areaOf(a)}" href="${esc(a.url)}"${sec && sec.id === a.id ? ' class="on" aria-current="page"' : ''}>${glyph(a)}<span>${esc(short(a.title))}</span></a>`).join('')}</div>`).join('');
}
function drawRail(){ const m = menuHTML(); $('railApps').innerHTML = m; $('tab-sec').dataset.area = sec ? areaOf(appOf(sec.id)) : ''; }
const todoArea = t => appOf(t.app) ? areaOf(appOf(t.app)) : 'plan';
function todoRow(t, today){ const a = appOf(t.app), s = a ? short(a.title) : ''; return `<div class="item${t.done ? ' done' : ''}" data-area="${todoArea(t)}">${t.tick ? `<button type="button" class="tick" role="checkbox" aria-checked="${t.done}" ${t.occ ? `data-chore="${t.cid}" data-occ="${esc(t.occ)}"` : `data-tick="${esc(t.id)}"${t.at ? ` data-at="${t.at}"` : ''}`} aria-label="${esc(t.title)}">${svg('<path d="m5 12.500 4.500 4.500L19 7.500"/>')}</button>` : `<span class="mark">${t.info ? svg('<path d="M4 6h16v14H4zM4 10.500h16M8 3.500V7M16 3.500V7"/>') : a ? glyph(a) : ''}</span>`}<div><span class="t">${esc(t.title)}</span>${a ? `<a class="soft small" href="${esc(a.url)}">${esc(s)}</a>` : t.sub ? `<span class="soft small">${esc(t.sub)}</span>` : t.hermes ? `<span class="soft small">Hermes, ${esc(t.time)}</span>` : ''}</div><span class="w ${!t.done && t.due < today ? 'late' : ''}">${t.done ? 'Done' : whenText(t.due, today)}</span></div>`; }
/* Planner: your calendar, to-dos and what Hermes runs, on one page. A month to look around in, then the list */
let planSee = 'all', planDay = '', planAll = false;
function drawPlanner(){
  const p = $('planP'); if($('tab-planner').classList.contains('hidden')) return;
  const today = ymd(new Date()), start = plus(today, -parse(today).getDay()), D = Array.from({length:35}, (_, i) => plus(start, i)), end = D[34], many = calD.cals.filter(c => c.on).length > 1, nm = id => (calD.cals.find(c => c.id === id) || {}).name || '', EVR = evRow(many, nm), TDR = tdRow(today);
  if(planDay && (planDay < today || planDay > end)) planDay = '';
  const E = planSee === 'todo' ? [] : evDays(today, end).filter(x => x.e.day || x.t1 * 1000 > Date.now() || x.d > today || x.t1 === x.t0), T = planSee === 'events' ? [] : todos().filter(t => t.due <= end), late = T.filter(t => !t.done && t.due < today);
  const dots = d => [...new Set([...(E.some(x => x.d === d) ? ['plan'] : []), ...T.filter(t => t.due === d && !t.done).map(todoArea)])].slice(0, 4);
  const months = [...new Set([fmt(today, {month:'long'}), fmt(end, {month:'long'})])].join(' and ');
  const grid = `<div class="mcal" role="group" aria-label="The next five weeks">${D.slice(0, 7).map(d => `<span class="soft small">${fmt(d, {weekday:'short'})}</span>`).join('')}${D.map(d => { const past = d < today, o = past ? [] : dots(d); return `<button type="button" data-pday="${d}"${past ? ' disabled' : ''} class="${d === today ? 'now' : ''}" aria-pressed="${planDay === d}" aria-label="${esc(fmt(d, {weekday:'long', month:'long', day:'numeric'}))}${o.length ? ', has something planned' : ''}">${+d.slice(8)}<i>${o.map(x => `<b data-area="${x}"></b>`).join('')}</i></button>`; }).join('')}</div>`;
  let n = 0, held = 0; const list = D.filter(d => d >= today && (!planDay || d === planDay)).map(d => { const at = r => r.x ? (r.x.e.day || !r.x.first ? -1 : r.x.t0) : r.t.at || 0, rows = [...E.filter(x => x.d === d).map(x => ({x})), ...T.filter(t => t.due === d).map(t => ({t}))].sort((a, b) => at(a) - at(b));
    if(!rows.length) return planDay || d === today ? `<h3 class="day">${esc(d === today ? 'Today, ' + fmt(d, {month:'short', day:'numeric'}) : fmt(d, {weekday:'long', month:'short', day:'numeric'}))}</h3><p class="soft">Nothing planned.</p>` : ''; if(!planDay && !planAll && n >= 25){ held += rows.length; return ''; } n += rows.length;
    return `<h3 class="day">${esc(gap(today, d) < 2 ? whenText(d, today) + ', ' + fmt(d, {month:'short', day:'numeric'}) : fmt(d, {weekday:'long', month:'short', day:'numeric'}))}</h3>` + rows.map(r => r.x ? EVR(r.x) : TDR(r.t)).join(''); }).join('');
  const note = calD.err ? (calD.err === 'auth' ? 'Fastmail stopped accepting the app password. Connect again in Settings.' : calD.msg) : calD.partial ? 'Some repeating events may be missing.' : '';
  p.innerHTML = `<div class="plan2"><div class="pcol"><section class="pnl pcal"><div class="top"><h2>${esc(months)}</h2>${planDay ? '<button type="button" class="linkish" data-pday="">Show every day</button>' : ''}</div>${grid}</section><section class="pnl phermes" id="hermesP"></section></div>
    <section class="pnl plist"><div class="seg" role="group" aria-label="What to show">${[['all', 'Everything'], ['events', 'Calendar'], ['todo', 'To do']].map(([k, t]) => `<button type="button" data-see="${k}" aria-pressed="${planSee === k}">${t}</button>`).join('')}</div>${note ? `<p class="small late">${esc(note)}</p>` : ''}
    ${failed ? '<p class="soft">Couldn’t load this. Reload the page to try again.</p>' : !loaded ? '<p class="soft">Loading…</p>' : (late.length && !planDay ? '<h3 class="day">Late</h3>' + late.map(TDR).join('') : '') + (list || (late.length ? '' : `<p class="soft">Nothing in the next five weeks.</p>`)) + (held || (planAll && n > 25) ? `<p class="agmore"><button type="button" class="btn small" data-pall>${held ? 'Show ' + held + ' more' : 'Show less'}</button></p>` : '')}
    ${loaded && !calD.connected && planSee !== 'todo' ? '<p class="soft small hint">Your own events aren’t here yet. <button type="button" class="linkish" data-tabto="account">Connect your calendar</button></p>' : ''}</section></div>`;
  drawHermes();
}
/* scheduled tasks and projects. The same job set up in several profiles shows as one line */
function drawHermes(){
  const p = $('hermesP'); p.hidden = !hermes.connected; if(p.hidden) return;
  const G = new Map(); for(const t of hermes.tasks){ const k = [t.title, t.next, t.paused].join('|'), g = G.get(k); if(g) g.who.push(t.profile); else G.set(k, {...t, who:[t.profile]}); }
  const today = ymd(new Date()), T = [...G.values()].sort((a, b) => a.paused - b.paused || (a.next || 1e12) - (b.next || 1e12)), who = w => w.length > 2 ? w.length + ' profiles' : w.map(x => x === 'default' ? 'Main profile' : x.charAt(0).toUpperCase() + x.slice(1)).join(' and '), when = t => t.paused ? 'Paused' : t.often ? 'Runs often' : t.next ? whenText(ymd(new Date(t.next * 1000)), today).replace(/^\d+ days? late$/, 'Overdue') + ', ' + clockAt(t.next) : 'Not scheduled';
  const old = hermes.updated && Date.now() / 1000 - hermes.updated > 3600;
  p.innerHTML = `<div class="top"><h2>Scheduled in Hermes</h2><span class="small ${old ? 'late' : 'soft'}">${hermes.updated ? esc((old ? 'Last update ' : '') + ctx.when(hermes.updated)) : 'Waiting for the first update'}</span></div>` + (T.length ? T.map(t => `<div class="item"><span class="mark">${svg('<circle cx="12" cy="12" r="8"/><path d="M12 7.500V12l3 2"/>')}</span><div><span class="t">${esc(t.title)}</span><span class="soft small">${esc(who(t.who))}${t.todo ? ', on your to-do list' : ''}</span></div><span class="w">${esc(when(t))}</span></div>`).join('') : hermes.updated ? '<p class="soft">No scheduled tasks.</p>' : '') +
    (hermes.updated ? `<div class="top" style="margin-top:20px"><h2>Projects in Hermes</h2></div>` + (hermes.projects.length ? hermes.projects.map(x => `<div class="nrow"><div><span>${esc(x.name)}</span></div><span class="soft small">${esc(who([x.profile]))}</span></div>`).join('') : '<p class="soft">None yet. Projects you create in Hermes show up here.</p>') : '');
}
function draw(){
  if(!ctx.me) return;
  const C = cardList(), small = shown(C, 's'); drawRail(); drawScene(); drawNext();
  /* one or two numbers sit beside the list; more than that get a row of their own */
  const beside = small.length < 3, kp = $('kpis'), col = $('wide').parentElement; if(beside !== (kp.parentElement === col)) beside ? col.prepend(kp) : $('home2').before(kp);
  kp.style.setProperty('--n', [0, 1, 2, 3, 4, 3, 3, 4, 4][small.length]); kp.hidden = !small.length; $('kpis').innerHTML = small.map(c => c.draw()).join(''); $('wide').innerHTML = shown(C, 'l').map(c => c.draw()).join('');
  drawOpts(); drawAgenda(); drawPlanner();
}
function load(){ return ctx.api('/api/home').then(d => { shared = d.shared; done = d.done; hermes = d.hermes || hermes; calD = d.calendar || calD; loaded = true; failed = false; draw(); calRefresh(); refreshOld(); }, () => { failed = !loaded; draw(); }); }

/* ---------- customize and search ---------- */
function drawCust(){
  const C = cardList(), sec = (z, t) => { const on = shown(C, z); const row = c => { const is = on.includes(c), full = !is && on.length >= LIMIT[z]; return `<div class="opt"><label><input type="checkbox" data-card="${esc(c.id)}"${is ? ' checked' : ''}${full ? ' disabled' : ''}>${esc(c.name)}</label>${is && on[0] !== c ? `<button type="button" class="btn small" data-up="${esc(c.id)}" aria-label="Move ${esc(c.name)} earlier">Move up</button>` : ''}</div>`; }, rest = C.filter(c => c.size === z && !on.includes(c));
    return `<h3>${t}</h3>` + on.map(row).join('') + (rest.length ? `<h4>${on.length >= LIMIT[z] ? 'More cards. Untick one above to make room.' : 'More cards'}</h4>` + rest.map(row).join('') : ''); };
  $('custIn').innerHTML = `<div class="top"><h2>Customize Home</h2><button type="button" class="btn small" data-close>Done</button></div>` + sec('s', 'Numbers, up to 8') + sec('l', 'Larger cards, up to 4') + (Array.isArray(ctx.prefs.cards) ? '<p style="margin-top:16px"><button type="button" class="btn small" data-suggest>Use the suggested cards</button></p>' : '');
}
function setCards(list){ const y = $('cust').scrollTop; ctx.prefs.cards = list && !list.includes(WISH) ? [...list.filter(x => x !== NO_WISH), NO_WISH] : list && list.filter(x => x !== NO_WISH); ctx.savePrefs(); draw(); drawCust(); $('cust').scrollTop = y; }
/* cards that are on screen now, plus chosen ones whose app isn't sharing at the moment (so they come back later) */
const current = () => { const C = cardList(), on = [...shown(C, 's'), ...shown(C, 'l')].map(c => c.id); return on.concat(chosen().filter(i => i.startsWith('x:') && !C.some(c => c.id === i))); };
function fillFind(){
  const q = $('findQ').value.trim().toLowerCase(), A = ctx.apps.filter(a => (short(a.title) + ' ' + a.title + ' ' + (a.description || '') + ' ' + catOf(a)).toLowerCase().includes(q)), T = q ? todos().filter(t => !t.done && t.title.toLowerCase().includes(q)).slice(0, 12) : [], today = ymd(new Date());
  $('found').innerHTML = [['planner', 'Planner', 'calendar to do list scheduled hermes'], ['usage', 'AI usage', 'tokens cost limit plan claude hermes'], ['ask', 'Ask AI', ''], ['account', 'Settings', '']].filter(x => q && (x[1] + ' ' + x[2]).toLowerCase().includes(q)).map(x => `<a class="srow" href="#${x[0]}" data-tabto="${x[0]}"><b>${x[1]}</b></a>`).join('') + (q.length > 2 ? ctx.allApps.filter(a => optOf(a).toLowerCase().includes(q)).map(a => optRow(a).replace('</b>', ' settings</b>')).join('') : '') + A.map(a => `<a class="srow" href="${esc(a.url)}">${glyph(a)}<span><b>${esc(short(a.title))}</b><span class="soft small">${esc(a.description || '')}</span></span></a>`).join('') + T.map(t => { const a = appOf(t.app); return a ? `<a class="srow" href="${esc(a.url)}">${glyph(a)}<span>${esc(t.title)}<span class="soft small">${esc(short(a.title))}, ${whenText(t.due, today)}</span></span></a>` : ''; }).join('') || `<p class="soft">${ctx.apps.length ? 'Nothing matches. Try a section, like Budget.' : 'There aren’t any sections yet.'}</p>`;
}
function openFind(){ $('findQ').value = ''; fillFind(); $('find').showModal(); }
$('findBtn').onclick = openFind; $('findQ').oninput = fillFind;
$('findQ').onkeydown = e => { if(e.key === 'Enter'){ e.preventDefault(); const a = $('found').querySelector('a'); if(a) a.click(); } };
$('custBtn').onclick = () => { drawCust(); $('cust').showModal(); };
/* on a phone, an open section has its own tabs at the bottom, so this menu also carries The Keep's */
const phoneMenu = () => `<div class="set">${[['home', 'Home', '<path d="M3.500 11 12 4l8.500 7M6 9.500V20h12V9.500"/>'], ['ask', 'Ask AI', '<path d="M20 12a8 8 0 0 1-11.600 7.100L4 20l1-4.200A8 8 0 1 1 20 12zM9 10.500h6M9 13.500h4"/>'], ['account', 'Settings', '<circle cx="12" cy="12" r="3"/><path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.600 5.600l2.100 2.100M16.300 16.300l2.100 2.100M18.400 5.600l-2.100 2.100M7.700 16.300l-2.100 2.100"/>']].map(o => `<a href="#${o[0]}" data-tabto="${o[0]}">${svg(o[2])}<span>${o[1]}</span></a>`).join('')}</div>`;
$('menuBtn').onclick = $('secMenu').onclick = () => { $('menuApps').innerHTML = (sec && view === 'app' ? phoneMenu() : '') + menuHTML(); $('menuD').showModal(); $('menuD').scrollTop = 0; };
for(const i of ['find', 'cust', 'menuD']) $(i).addEventListener('click', e => { if(e.target === $(i)) $(i).close(); });
$('cust').addEventListener('click', e => { const b = e.target.closest('button'); if(!b) return; if('close' in b.dataset) return $('cust').close(); if('suggest' in b.dataset) return setCards(null);
  const L = current(), C = cardList(), c = C.find(x => x.id === b.dataset.up), same = L.filter(i => (C.find(x => x.id === i) || {}).size === c.size), p = same[same.indexOf(c.id) - 1], i = L.indexOf(p), j = L.indexOf(c.id); [L[i], L[j]] = [L[j], L[i]]; setCards(L); });
$('cust').addEventListener('change', e => { const id = e.target.dataset.card; if(id) setCards(e.target.checked ? [...current(), id] : current().filter(x => x !== id)); });
document.addEventListener('keydown', e => { const t = e.target, typing = /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable, k = e.key.toLowerCase() === 'k' && (e.ctrlKey || e.metaKey);
  if(((e.key === '/' && !typing) || k) && ctx.me && !ctx.me.must_change && !document.querySelector('dialog[open]')){ e.preventDefault(); openFind(); } });

/* ---------- Settings: connect Hermes ---------- */
let newKey = '';
function drawHermesSet(){
  const T = hermes.tasks.filter(t => !t.often);
  $('hermesSet').innerHTML = `<h2>Hermes</h2>` + (newKey ? `<p>Copy this key now. It won’t be shown again.</p><div class="keyrow"><code id="hKey">${esc(newKey)}</code><button type="button" class="btn small" data-h="copy">Copy</button></div><p class="soft small">Paste it only into the setup command, not into a chat. It can send task, reminder and project names and wishlist prices here, collect the reminders you’ve ticked, and read the names of wishlist items planned for this year and next. It can’t sign in or read anything else.</p>` : `<p class="soft">${hermes.connected ? (hermes.updated ? 'Connected. Last update ' + esc(ctx.when(hermes.updated)) + '.' : 'Waiting for the first update from Hermes.') : 'Show your scheduled tasks and projects on Home.'}</p>`)
    + `<div class="row"><button type="button" class="btn ${hermes.connected ? '' : 'primary'}" data-h="connect">${hermes.connected ? 'Make a new key' : 'Connect Hermes'}</button>${hermes.connected ? '<button type="button" class="btn danger" data-h="off">Disconnect</button>' : ''}</div>`
    + (T.length ? `<h3>Put these on my to-do list</h3>${T.map(t => `<div class="opt"><label><input type="checkbox" data-htodo="${esc(t.id)}"${t.todo ? ' checked' : ''}><span>${esc(t.title)} <span class="soft small">${esc(t.profile === 'default' ? 'Main profile' : t.profile)}</span></span></label></div>`).join('')}` : '');
}
$('hermesSet').addEventListener('click', e => { const b = e.target.closest('[data-h]'); if(!b) return; const h = b.dataset.h;
  if(h === 'copy'){ const sel = () => { const r = document.createRange(); r.selectNodeContents($('hKey')); getSelection().removeAllRanges(); getSelection().addRange(r); ctx.toast('Key selected. Copy it now.'); }; return navigator.clipboard ? navigator.clipboard.writeText(newKey).then(() => ctx.toast('Copied'), sel) : sel(); }
  if(h === 'connect'){ if(hermes.connected && !confirm('Make a new key? The old one stops working right away.')) return; ctx.api('/api/hermes/connect', {method:'POST', json:{}}).then(r => { newKey = r.key; hermes.connected = true; drawHermesSet(); }).catch(ctx.fail); }
  if(h === 'off' && confirm('Disconnect Hermes? Its tasks and projects disappear from Home. Nothing changes in Hermes.')) ctx.api('/api/hermes/disconnect', {method:'POST', json:{}}).then(r => { newKey = ''; hermes = r; drawHermesSet(); }).catch(ctx.fail); });
$('hermesSet').addEventListener('change', e => { const id = e.target.dataset.htodo; if(id) ctx.api('/api/hermes/todo', {method:'POST', json:{id, on:e.target.checked}}).then(r => { hermes = r; }).catch(x => { ctx.fail(x); drawHermesSet(); }); });
/* ---------- Settings: answers from Hermes. The key goes straight to the server and isn't kept on the page ---------- */
const AT = [['private', 'Money, health, time off, cars, house, and mixed questions'], ['language', 'Language'], ['fun', 'Books and games']]; let agentD = null;
function drawAgentSet(){ const d = agentD, box = $('agentSet'); box.hidden = !d || !(d.admin || d.connected); if(box.hidden) return;
  box.innerHTML = `<h2>Answers from Hermes</h2><p class="soft">${d.connected ? 'Connected. Questions go to the agents below, and the answers show up here.' : 'Ask questions in The Keep and read the answers here, instead of copying them to an AI.'}</p>`
    + (d.admin ? `<form id="agForm" autocomplete="off">${d.connected ? '' : `<label class="alab" for="agUrl">Hermes API address</label><input id="agUrl" inputmode="url" placeholder="http://192.168.1.50:8642"><label class="alab" for="agKey">API key</label><input id="agKey" type="password" autocomplete="new-password">`}
      <details${d.connected ? ' open' : ''}><summary>Which agent answers</summary>${AT.map(([k, n]) => `<label class="alab" for="ag_${k}">${n}</label><input id="ag_${k}" value="${esc(d.routes[k])}" autocapitalize="none" spellcheck="false">`).join('')}</details>
      <p class="soft small">The Keep only sends to an agent with its tools turned off for API requests, so a question can’t run or change anything. Questions are cleared from Hermes’ history after ${d.days} days.</p><p class="small late" id="agErr" role="alert"></p>
      <div class="row"><button class="btn primary" id="agGo">${d.connected ? 'Save' : 'Connect'}</button>${d.connected ? '<button type="button" class="btn danger" id="agOff">Disconnect</button>' : ''}</div></form>` : ''); }
const agentNew = r => { const was = agentD && agentD.connected; agentD = r; drawAgentSet(); if(was !== r.connected) for(const id of [...F.keys()]) dropFrame(id); };   /* open sections learn about it when they load again */
$('agentSet').addEventListener('submit', e => { e.preventDefault(); const b = $('agGo'), was = b.textContent, json = {routes:Object.fromEntries(AT.map(([k]) => [k, $('ag_' + k).value]))}; if($('agUrl')){ json.url = $('agUrl').value; json.key = $('agKey').value; }
  b.disabled = true; b.textContent = 'Checking…'; $('agErr').textContent = ''; ctx.api('/api/agent/' + (json.url === undefined ? 'routes' : 'connect'), {method:'POST', json}).then(r => { agentNew(r); ctx.toast('Hermes is ready'); }, x => { b.disabled = false; b.textContent = was; $('agErr').textContent = x.message; }); });
$('agentSet').addEventListener('click', e => { if(e.target.id === 'agOff' && confirm('Stop getting answers from Hermes? The saved address and key are deleted here, and the questions The Keep sent are cleared from Hermes.')) ctx.api('/api/agent/disconnect', {method:'POST', json:{}}).then(agentNew).catch(ctx.fail); });
/* ---------- Settings: connect the calendar. The password goes straight to the server and isn't kept on the page ---------- */
function drawCalSet(){
  const ok = calD.connected, form = !ok || calD.err === 'auth';
  $('calSet').innerHTML = `<h2>Fastmail calendar</h2>` + (ok ? `<p class="${calD.err ? 'late' : 'soft'}">${calD.err ? esc(calD.msg) : 'Connected, view only. Last update ' + esc(ctx.when(calD.updated)) + '.'}</p>` : '<p class="soft">Show your events on Home. The Keep can only view them.</p>')
    + (form ? `<form id="calForm"><p class="soft small">In Fastmail, go to Settings, then Privacy &amp; Security, then Manage app passwords. Make one with access to Calendars.</p><label class="fld">Main Fastmail address<input id="calEmail" type="email" autocomplete="off" required></label><label class="fld">App password<input id="calPw" type="password" autocomplete="off" required></label><p class="soft small">It’s saved encrypted on this server and only sent to Fastmail.</p><p class="late small" id="calErr" role="alert"></p><button class="btn primary">Connect calendar</button></form>` : '')
    + (ok && calD.cals.length ? `<h3>Show these calendars</h3>${calD.cals.map(c => `<div class="opt"><label><input type="checkbox" data-cal="${esc(c.id)}"${c.on ? ' checked' : ''}><span>${esc(c.name)}</span></label></div>`).join('')}` : '')
    + (ok ? `<div class="row" style="margin-top:12px">${form ? '' : '<button type="button" class="btn" data-c="now">Update now</button>'}<button type="button" class="btn danger" data-c="off">Disconnect</button></div>` : '');
}
const calPost = (p, json) => ctx.api('/api/calendar/' + p, {method:'POST', json}).then(r => { calD = r; drawCalSet(); return r; });
$('calSet').addEventListener('submit', e => { e.preventDefault(); const b = e.target.querySelector('button'), json = {email:$('calEmail').value, password:$('calPw').value}; b.disabled = true; b.textContent = 'Connecting…'; $('calErr').textContent = '';
  calPost('connect', json).then(() => ctx.toast('Calendar connected'), x => { b.disabled = false; b.textContent = 'Connect calendar'; $('calPw').value = ''; $('calErr').textContent = x.message; }); });
$('calSet').addEventListener('click', e => { const b = e.target.closest('[data-c]'); if(!b) return;
  if(b.dataset.c === 'now'){ b.disabled = true; calPost('refresh', {force:true}).catch(x => { ctx.fail(x); drawCalSet(); }); }
  if(b.dataset.c === 'off' && confirm('Disconnect the calendar? The saved password and events are deleted here. Nothing changes in Fastmail.')) calPost('disconnect', {}).catch(ctx.fail); });
$('calSet').addEventListener('change', e => { const id = e.target.dataset.cal; if(!id) return; document.querySelectorAll('[data-cal]').forEach(x => { x.disabled = true; }); calPost('show', {id, on:e.target.checked}).catch(x => { ctx.fail(x); drawCalSet(); }); });
function settings(){ smart.settings(); ctx.api('/api/agent').then(r => { agentD = r; if(!$('agKey') || !$('agKey').value && !$('agUrl').value) drawAgentSet(); }).catch(ctx.fail); drawCalSet(); ctx.api('/api/calendar').then(r => { calD = r; if(!$('calPw') || !$('calPw').value && !$('calEmail').value) drawCalSet(); }).catch(ctx.fail); newKey = ''; drawHermesSet(); ctx.api('/api/hermes').then(r => { hermes = r; if(!newKey) drawHermesSet(); }).catch(ctx.fail); }

let busy = false;
document.addEventListener('click', e => {
  const b = e.target.closest && e.target.closest('button,a[data-tabto]'); if(!b) return; const d = b.dataset; if(b.tagName === 'A') e.preventDefault();
  if('see' in d){ planSee = d.see; drawPlanner(); const f = $('planP').querySelector(`[data-see=${d.see}]`); if(f) f.focus({preventScroll:true}); }
  else if('pall' in d){ planAll = !planAll; drawPlanner(); }
  else if('pday' in d){ planDay = planDay === d.pday ? '' : d.pday; drawPlanner(); const f = $('planP').querySelector(`.mcal [data-pday="${d.pday || ymd(new Date())}"]`); if(f) f.focus({preventScroll:true}); }
  else if('week' in d){ wholeWeek = !wholeWeek; drawAgenda(); const f = $('agP').querySelector('[data-week]'); if(f) f.focus({preventScroll:true}); }
  else if('day' in d){ pickDay = pickDay === d.day ? '' : d.day; drawAgenda(); const f = $('agP').querySelector(`[data-day="${d.day || ymd(new Date())}"]`); if(f) f.focus({preventScroll:true}); }
  else if(d.tabto) ctx.showTab(d.tabto);
  else if('wx' in d) ctx.weatherSettings();
  else if(d.wishgo){ const a = appOf(+d.wishgo); if(a){ ctx.showTab('sec', a.slug); const f = F.get(a.id); if(f) f.up.then(() => f.el.contentWindow && f.el.contentWindow.postMessage({keepPage:'wishlist'}, '*')); } }
  else if(d.open){ const a = appOf(+d.open); if(a) ctx.showTab('sec', a.slug); }
  else if(d.chore && !busy){ const on = b.getAttribute('aria-checked') !== 'true'; busy = true;
    ctx.api('/api/hermes/chore', {method:'POST', json:{id:+d.chore, occ:d.occ, on}}).then(r => { hermes = r; }).catch(ctx.fail).then(() => { busy = false; draw(); const f = [...document.querySelectorAll('[data-chore]')].find(x => x.offsetParent && x.dataset.chore === d.chore && x.dataset.occ === d.occ); if(f) f.focus({preventScroll:true}); }); }
  else if(d.tick && !busy){
    if(d.at){ const on = b.getAttribute('aria-checked') !== 'true'; busy = true;
      return void ctx.api('/api/hermes/tick', {method:'POST', json:{id:d.tick, at:+d.at, on}}).then(r => { hermes = r; }).catch(ctx.fail).then(() => { busy = false; draw(); const f = [...document.querySelectorAll('[data-at]')].find(x => x.offsetParent && x.dataset.tick === d.tick && x.dataset.at === d.at); if(f) f.focus({preventScroll:true}); }); }
    const today = ymd(new Date()), t = upkeep(today).find(x => x.id === d.tick); if(!t) return;
    if(t.done && t.by !== 'home') return ctx.toast('This was ticked off in another app. Undo it there.');
    busy = true;
    ctx.api('/api/home/upkeep', {method:'POST', json:{id:t.id, date:today, on:!t.done}}).then(r => { done = r.done; const u = upkeepLink(); if(u) dropFrame(u.app); })   /* the House Tracker logs it when it opens again */.catch(ctx.fail).then(() => { busy = false; draw(); const f = [...document.querySelectorAll('[data-tick]')].find(x => x.offsetParent && x.dataset.tick === t.id); if(f) f.focus({preventScroll:true}); });
  }
});
const recolor = () => { for(const f of F.values()) if(f.el.contentWindow) f.el.contentWindow.postMessage({keepTheme:skin()}, '*'); };
addEventListener('pv-theme', recolor);
const asker = window.PVAsk({api:ctx.api, change:doIn, esc, fail:ctx.fail, box:$('askP'), app:id => ctx.allApps.find(a => a.id === id), short, order:L => grouped(L).flatMap(g => g[1].sort(inPlace)), ready:() => ctx.allApps.length > 0});
asker.resume();
new MutationObserver(recolor).observe(document.documentElement, {attributes:true, attributeFilter:['data-theme']});
document.addEventListener('visibilitychange', () => { if(!document.hidden && ctx.me && !ctx.me.must_change){ load(); if(location.hash === '#usage') usage.load(); } });
return {draw, load, section, closeSection, dropFrame, sectionName:() => sec ? short(sec.title) : '', short, ask:() => asker.open(), usage:usage.load, grouped, catOf, catNames:() => { const L = [...new Set([...GROUPS.map(g => g[0]), 'Other', ...ctx.apps.map(catOf)])]; return L.sort((a, b) => rank(a) - rank(b) || a.localeCompare(b)); }, settings, bounds:() => gl && gl.bounds && gl.bounds()};
};
