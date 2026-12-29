/* AI usage: how much of the plan is left, what used it, and what to change. The numbers come from extras/keep_usage.py.
   Fixed rules pick the suggestions, so this page never uses any AI itself. It only suggests: nothing here can change Hermes.
   Every name, title and model goes through esc() before it reaches innerHTML; the rest are numbers the server checked. */
window.PVUsage = function (o) {
'use strict';
const {esc, api, box, when, fail, toast} = o;
let d = null, span = 7, busy = false, err = false;

/* dollars per million tokens for a saved chat: reading it back, and loading it again after the saved copy is gone.
   Only models listed here get a savings estimate */
const PRICE = [[/opus-5[-.][5-9]/, .2, 8], [/sonnet-5[-.][6-9]/, .1, 4]], price = m => PRICE.find(p => p[0].test(m));
const BIG = 120000, FRESH = 25000, CAP = 200000, IDLE = 3300;      // tokens: a big chat, a new one, and the settings suggested; seconds
const usd = n => n >= 10 ? '$' + Math.round(n).toLocaleString('en-US') : n >= 1 ? '$' + n.toFixed(2) : n > 0 ? 'under $1' : '$0';
const tok = n => n >= 1e9 ? (n / 1e9).toFixed(1) + 'B' : n >= 1e6 ? (n >= 1e7 ? Math.round(n / 1e6) : (n / 1e6).toFixed(1)) + 'M' : n >= 1000 ? Math.round(n / 1000) + 'K' : String(Math.round(n));
const plural = (n, one, many) => n.toLocaleString('en-US') + ' ' + (n === 1 ? one : many || one + 's');
const who = w => w === 'default' ? 'Main profile' : w.charAt(0).toUpperCase() + w.slice(1);
const plus = (s, n) => { const x = new Date(s + 'T12:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
const dayName = (s, f) => new Date(s + 'T12:00:00').toLocaleDateString(undefined, f || {month:'short', day:'numeric'});
const named = c => c.title ? '“' + c.title + '”' : 'An untitled chat';

/* one row a day for each profile, model and kind of work */
const rows = (u, n) => { const from = plus(u.today, 1 - n); return u.days.filter(r => r[0] >= from).map(r => ({d:r[0], who:r[1], model:r[2], kind:r[3], calls:r[4], tokens:r[5] + r[6] + r[7] + r[8], cost:r[9]})); };
const sum = (L, k) => L.reduce((a, x) => a + x[k], 0);
function by(L, f){ const M = new Map(); for(const x of L){ const k = f(x), m = M.get(k) || {k, tokens:0, cost:0}; m.tokens += x.tokens; m.cost += x.cost; M.set(k, m); } return [...M.values()].sort((a, b) => b.cost - a.cost || b.tokens - a.tokens); }

/* what to change, biggest saving first */
function advice(u){
  const R = rows(u, 30), total = sum(R, 'cost'), out = [], C = u.chats.filter(c => c.kind === 'chat' && price(c.model) && c.cost > 0);
  const need = (names, ok, cmd) => [...new Set(names)].filter(n => !(u.set[n] && ok(u.set[n]))).map(cmd), add = x => { if(x.save >= 1 || x.save == null) out.push(x); };
  { const L = C.map(c => ({c, save:Math.min(c.cost / 2, c.back * Math.max(0, c.size - FRESH) * (price(c.model)[2] - price(c.model)[1]) / 1e6)})).filter(x => x.c.back && x.c.size > BIG / 2 && x.save > 0), n = L.reduce((a, x) => a + x.c.back, 0);
    if(L.length) add({id:'back', save:sum(L, 'save'), title:'Start a new chat after a long break',
      why:`You came back to ${L.length === 1 ? 'a big chat' : plural(L.length, 'big chat')} ${n === 1 ? 'once' : n + ' times'} after more than an hour. By then the fast, cheap copy of the chat is gone, so all of it is loaded again at about 40 times the price.`,
      tip:'New task, new chat. To carry something over, ask for a short summary and paste it in.', auto:'Or have Hermes shorten a chat when you return to it. Older parts become a summary.',
      cmd:need(L.map(x => x.c.who), s => s.idle > 0, n => `hermes -p ${n} config set compression.idle_compact_after_seconds ${IDLE}`)}); }
  { const L = C.map(c => ({c, save:Math.min(c.cost / 2, c.calls * Math.max(0, c.size - BIG) * price(c.model)[1] / 1e6)})).filter(x => x.save > 0).sort((a, b) => b.save - a.save), c = L[0] && L[0].c;
    if(c) add({id:'size', save:sum(L, 'save'), title:'Keep chats shorter',
      why:`Every step reads the whole chat again. ${named(c)} averaged ${tok(c.size)} tokens a step over ${plural(c.calls, 'step')}.`,
      tip:'Finish one feature or fix per chat.', auto:`Or have Hermes summarize sooner, at ${tok(CAP)} tokens. It can lose small details from early in the chat.`,
      cmd:need(L.map(x => x.c.who), s => s.cap > 0 && s.cap <= CAP, n => `hermes -p ${n} config set compression.threshold_tokens ${CAP}`)}); }
  { const L = R.filter(r => r.kind === 'suggest' && r.cost > 0), P = by(L, r => r.who).filter(x => x.cost >= .5).map(x => x.k);
    if(L.length) add({id:'suggest', save:sum(L, 'cost'), title:'Turn off the suggested next message',
      why:`After each answer, Hermes guesses what you’ll type next. It did that ${plural(sum(L, 'calls'), 'time')}, reading the whole chat each time.`,
      tip:'', auto:'If you don’t use those gray suggestions, switch them off.', cmd:need(P, s => !s.suggest, n => `hermes -p ${n} config set display.prompt_suggestions false`)}); }
  { const L = R.filter(r => r.kind === 'job' && price(r.model)), c = sum(L, 'cost');
    if(c >= 1) out.push({id:'jobs', save:null, cost:c, title:'Try a lighter model for scheduled jobs', why:`Scheduled jobs used ${usd(c)} on ${[...new Set(L.map(r => r.model))].join(' and ')}. Simple lookups and reminders often do fine on a smaller model.`,
      tip:'Ask Hermes to list your scheduled jobs with their models, then switch one and compare the answers.', auto:'', cmd:[]}); }
  out.sort((a, b) => (b.save || 0) - (a.save || 0));
  return {L:out, total, save:Math.min(total, sum(out.filter(x => x.save), 'save'))};
}

/* is the plan on course to last until it resets? */
const LEN = w => /week/i.test(w.label) ? 7 * 86400 : 5 * 3600;
function pace(w, now){
  const len = LEN(w), gone = Math.min(1, Math.max(0, 1 - (w.resets - now) / len)), end = gone > 0 ? w.used / gone : 0;
  return {gone:gone * 100, end, sure:gone >= .15, out:end > 100 ? w.resets - len + len * gone * 100 / w.used : 0};
}
const at = t => new Date(t * 1000).toLocaleString(undefined, {weekday:'long', hour:'numeric', minute:'2-digit', hour12:o.hour12()});
function plan(u){
  const now = Date.now() / 1000, W = u.limits ? u.limits.windows.filter(w => w.resets > now) : [], main = W.find(w => /week/i.test(w.label)) || W[0];
  if(!main) return `<section class="pnl"><h2>Your plan</h2><p class="soft">${u.limits ? 'Your plan has reset since the last reading. A new one comes within the hour.' : 'No reading yet. Plans that report a limit, like Claude’s, show up here within the hour.'}</p></section>`;
  const p = pace(main, now), left = Math.max(0, 100 - main.used), say = main.used >= 100 ? 'You’ve reached the limit.' : !p.sure ? 'It’s too early to tell how long it will last.' : p.out ? `At this pace it runs out ${esc(at(p.out))}.` : p.end < 60 ? `At this pace you’ll use about ${Math.round(p.end)}%, so there’s room for bigger work.` : `At this pace you’ll use about ${Math.round(p.end)}%, so it should last.`;
  const past = u.weeks.filter(w => w[0] < now && /^current week$/i.test(w[1])).slice(-4);
  return `<section class="pnl uplan"><div class="top"><h2>${/week/i.test(main.label) ? 'This week’s plan' : esc(main.label)}</h2><span class="small ${now - u.limits.at > 3 * 3600 ? 'late' : 'soft'}">Checked ${esc(when(u.limits.at))}</span></div>
    <p class="uleft"><b>${Math.round(left)}% left</b> <span class="soft">until ${esc(at(main.resets))}</span></p>
    <div class="ubar" role="img" aria-label="${Math.round(main.used)}% used, with ${Math.round(p.gone)}% of the time gone"><i class="${p.sure && p.out ? 'hot' : ''}" style="width:${Math.min(100, main.used)}%"></i><u style="left:${p.gone}%"></u></div>
    <p class="small soft ukey"><span>${Math.round(main.used)}% used</span><span>The line is today: ${Math.round(p.gone)}% of the time has passed</span></p>
    <p class="${p.sure && p.out || main.used >= 100 ? 'late' : ''}">${say}</p>
    ${W.filter(w => w !== main).map(w => `<div class="nrow"><div><span>${esc(w.label)}</span><span class="soft small">Resets ${esc(at(w.resets))}</span></div><b>${Math.round(100 - w.used)}% left</b></div>`).join('')}
    ${past.length ? `<div class="nrow"><div><span>Used in past weeks</span></div><span class="soft">${past.map(w => Math.round(w[2]) + '%').join(', ')}</span></div>` : ''}</section>`;
}
function tips(u){
  const A = advice(u);
  const one = x => `<li><div class="top"><h3>${esc(x.title)}</h3><b>${x.save == null ? '' : 'About ' + usd(x.save)}</b></div><p>${esc(x.why)}</p>${x.tip ? `<p>${esc(x.tip)}</p>` : ''}${x.cmd.length ? `<details><summary>Change it in Hermes</summary><p>${esc(x.auto)} Run this in the Hermes shell. It applies to new chats.</p>${x.cmd.map(c => `<div class="keyrow"><code>${esc(c)}</code><button type="button" class="btn small" data-ucopy="${esc(c)}">Copy</button></div>`).join('')}</details>` : x.auto ? '<p class="good small">The Hermes setting for this is on. These numbers drop as older chats leave the list.</p>' : ''}</li>`;
  return `<section class="pnl utips"><h2>What to change</h2>${A.L.length ? `<p class="soft">${A.save >= 1 ? `Roughly ${usd(A.save)} of the ${usd(A.total)} used in the last 30 days looks avoidable.` : 'From the last 30 days.'}</p><ul>${A.L.map(one).join('')}</ul>` : `<p class="soft">${A.total ? 'Nothing stands out in the last 30 days.' : 'Suggestions show up once there’s some use to look at.'}</p>`}</section>`;
}
const KIND = {chat:'Your chats', job:'Scheduled jobs', suggest:'Suggested next messages', warm:'Keeping chats ready between messages', helper:'Background helpers'};
function where(u){
  const R = rows(u, span), D = Array.from({length:span}, (_, i) => plus(u.today, i + 1 - span)), per = new Map(D.map(x => [x, 0])); for(const r of R) per.set(r.d, (per.get(r.d) || 0) + r.cost);
  const top = Math.max(...per.values(), 0), total = sum(R, 'cost'), first = u.days.reduce((a, r) => r[0] < a ? r[0] : a, u.today), best = D.find(x => per.get(x) === top);
  const list = (t, L, f) => L.length ? `<div><h3>${t}</h3>${L.map(x => `<div class="nrow"><div><span>${esc(f(x.k))}</span><span class="soft small">${tok(x.tokens)} tokens</span></div><b>${x.cost > 0 ? usd(x.cost) : '<span class="soft small">No price</span>'}</b></div>`).join('')}</div>` : '';
  return `<section class="pnl uwhere"><div class="top"><h2>Where it went</h2><div class="seg" role="group" aria-label="Period">${[7, 30].map(n => `<button type="button" data-uspan="${n}" aria-pressed="${span === n}">${n} days</button>`).join('')}</div></div>
    <p><b>${usd(total)}</b> <span class="soft">worth of use at pay-as-you-go prices${top ? `. The busiest day was ${esc(dayName(best))}, at ${usd(top)}` : ''}.${first > D[0] ? ` Records start ${esc(dayName(first))}.` : ''}</span></p>
    <div class="uchart" role="img" aria-label="${esc(D.filter(x => per.get(x) > 0).map(x => dayName(x) + ' ' + usd(per.get(x))).join(', ') || 'No use')}">${D.map(x => `<div title="${esc(dayName(x))}: ${usd(per.get(x))}"><i style="height:${top ? Math.max(per.get(x) > 0 ? 2 : 0, per.get(x) / top * 100) : 0}%"></i></div>`).join('')}</div>
    <div class="uaxis small soft"><span>${esc(dayName(D[0]))}</span><span>Today</span></div>
    <div class="ucols">${list('For', by(R, r => r.kind), k => KIND[k] || k)}${list('Profile', by(R, r => r.who), who)}${list('Model', by(R, r => r.model), m => m)}</div></section>`;
}
function chats(u){
  const L = u.chats.filter(c => c.cost > 0).slice(0, 8); if(!L.length) return '';
  return `<section class="pnl"><h2>Biggest chats and jobs</h2><p class="soft">Totals for each one, if used in the last 30 days.</p>${L.map(c => `<div class="nrow"><div><span>${esc(c.title || (c.kind === 'job' ? 'Scheduled job' : 'Untitled chat'))}</span><span class="soft small">${esc(who(c.who))}, ${plural(c.calls, 'step')}, ${tok(c.size)} tokens each${c.back ? `, ${plural(c.back, 'long break')}` : ''}</span></div><b>${usd(c.cost)}</b></div>`).join('')}</section>`;
}
function draw(){
  if(!d) return void (box.innerHTML = `<p class="soft">${err ? 'Couldn’t load this. Reload the page to try again.' : 'Loading…'}</p>`);
  const u = d.usage, open = new Set([...box.querySelectorAll('details[open]')].map(x => x.closest('li').querySelector('h3').textContent));
  if(!d.connected) return void (box.innerHTML = '<section class="pnl"><h2>Connect Hermes first</h2><p class="soft">This page shows what Hermes uses. <button type="button" class="linkish" data-tabto="account">Open Settings</button></p></section>');
  if(!u) return void (box.innerHTML = '<section class="pnl"><h2>Waiting for the first numbers</h2><p class="soft">Put keep_usage.py next to keep_sync.py in Hermes. The numbers arrive with the next update, usually within 10 minutes.</p></section>');
  const old = Date.now() / 1000 - d.updated > 3600;
  box.innerHTML = `${old ? `<p class="late">Hermes hasn’t sent new numbers since ${esc(when(d.updated))}.</p>` : ''}<div class="ugrid">${plan(u)}${tips(u)}${where(u)}${chats(u)}</div>
    <p class="soft small unote">Dollar amounts are Hermes’ estimates at pay-as-you-go prices. With a subscription, they show what uses it up, not what you’re billed. “No price” means Hermes doesn’t know that model’s price.${u.skipped.length ? ` Not counted: ${esc(u.skipped.map(who).join(', '))}.` : ''}</p>`;
  for(const x of box.querySelectorAll('details')) if(open.has(x.closest('li').querySelector('h3').textContent)) x.open = true;
}
function load(){ if(busy) return; busy = true; if(!d) draw(); api('/api/hermes/usage').then(r => { d = r; err = false; }, e => { err = !d; if(d) fail(e); }).then(() => { busy = false; draw(); }); }
box.addEventListener('click', e => { const b = e.target.closest('button'); if(!b) return;
  if(b.dataset.uspan){ span = +b.dataset.uspan; draw(); box.querySelector(`[data-uspan="${span}"]`).focus({preventScroll:true}); }
  if(b.dataset.ucopy){ const c = b.previousElementSibling, pick = () => { getSelection().selectAllChildren(c); toast('Selected. Copy it from here.'); }; if(navigator.clipboard) navigator.clipboard.writeText(b.dataset.ucopy).then(() => toast('Copied'), pick); else pick(); } });
return {load, advice, pace};
};
