/* AI usage: how much of the plan is left, what used it, and what to change. The numbers come from extras/keep_usage.py.
   Fixed rules pick the suggestions, so this page never uses any AI itself. It only suggests: nothing here can change Hermes.
   Every name, title and model goes through esc() before it reaches innerHTML; the rest are numbers the server checked. */
window.PVUsage = function (o) {
'use strict';
const {esc, api, box, when, fail, toast} = o;
let d = null, span = 7, busy = false, err = false, edit = '';

/* savings come measured from keep_usage.py, which goes through every logged AI call. CAP must match its CAP */
const CAP = 200000, IDLE = 3300;      // tokens and seconds, for the settings suggested
const usd = n => n >= 10 ? '$' + Math.round(n).toLocaleString('en-US') : n >= 1 ? '$' + n.toFixed(2) : n > 0 ? 'under $1' : '$0';
const tok = n => n >= 1e9 ? (n / 1e9).toFixed(1) + 'B' : n >= 1e6 ? (n >= 1e7 ? Math.round(n / 1e6) : (n / 1e6).toFixed(1)) + 'M' : n >= 1000 ? Math.round(n / 1000) + 'K' : String(Math.round(n));
const plural = (n, one, many) => n.toLocaleString('en-US') + ' ' + (n === 1 ? one : many || one + 's');
const who = w => w === 'default' ? 'Main profile' : w.charAt(0).toUpperCase() + w.slice(1);
const plus = (s, n) => { const x = new Date(s + 'T12:00:00Z'); x.setUTCDate(x.getUTCDate() + n); return x.toISOString().slice(0, 10); };
const dayName = (s, f) => new Date(s + 'T12:00:00').toLocaleDateString(undefined, f || {month:'short', day:'numeric'});
const named = c => c.title ? '“' + c.title + '”' : 'An untitled chat';

/* one row a day for each profile, model and kind of work */
const rows = (u, n) => { const from = plus(u.today, 1 - n); return u.days.filter(r => r[0] >= from).map(r => ({d:r[0], who:r[1], model:r[2], kind:r[3], at:r[4], calls:r[5], tokens:r[6] + r[7] + r[8] + r[9], cost:r[10]})); };
const sum = (L, k) => L.reduce((a, x) => a + x[k], 0);
function by(L, f){ const M = new Map(); for(const x of L){ const k = f(x), m = M.get(k) || {k, tokens:0, cost:0}; m.tokens += x.tokens; m.cost += x.cost; M.set(k, m); } return [...M.values()].sort((a, b) => b.cost - a.cost || b.tokens - a.tokens); }

/* a service with limits that start over is paid by plan, so its dollars are only what the same use would cost per token */
const inPlan = (u, p) => !!u.accounts[p] && u.accounts[p].windows.some(w => w.resets);
const pct = (n, all) => { const x = all ? n / all * 100 : 0; return x > 0 && x < 1 ? 'under 1%' : Math.round(x) + '%'; };
/* what to change, biggest saving first. Savings are a share of plan use, and dollars only where tokens are paid for */
function advice(u){
  const R = rows(u, 30), total = sum(R, 'cost'), out = [], C = u.chats.filter(c => c.kind === 'chat');
  const home = c => (by(R.filter(r => r.who === c.who && r.model === c.model), r => r.at)[0] || {k:''}).k, P = R.filter(r => inPlan(u, r.at)), planned = sum(P, 'cost'), ids = [...new Set(P.map(r => r.at))], plan = ids.length === 1 ? svc(u, ids[0]) : 'plan';
  const split = (L, k, f) => { const p = sum(L.filter(x => inPlan(u, f(x))), k); return {plan:p, paid:sum(L, k) - p}; };
  const need = (names, ok, cmd) => [...new Set(names)].filter(n => !(u.set[n] && ok(u.set[n]))).map(cmd), add = x => { if(x.save >= 1 || x.save == null) out.push(x); };
  { const L = C.map(c => ({c, save:c.save_back})).filter(x => x.save > 0), n = L.reduce((a, x) => a + x.c.back, 0);
    if(L.length) add({id:'back', save:sum(L, 'save'), ...split(L, 'save', x => home(x.c)), title:'Start a new chat after a break',
      why:`${n === 1 ? 'Once' : n + ' times'}, across ${plural(L.length, 'chat')}, you came back after the cheap saved copy had expired, so the whole chat was loaded again at full price. That was ${tok(L.reduce((a, x) => a + x.c.load, 0))} tokens more than new chats would have needed.`,
      tip:'New task, new chat. To carry something over, ask for a short summary and paste it in.', auto:'Or have Hermes shorten a chat when you return to it. Older parts become a summary. It saves a bit less than a new chat.',
      cmd:need(L.map(x => x.c.who), s => s.idle > 0, n => `hermes -p ${n} config set compression.idle_compact_after_seconds ${IDLE}`)}); }
  { const L = C.map(c => ({c, save:c.save_size})).filter(x => x.save > 0).sort((a, b) => b.save - a.save), c = L[0] && L[0].c;
    if(c) add({id:'size', save:sum(L, 'save'), ...split(L, 'save', x => home(x.c)), title:'Keep chats shorter',
      why:`Every step reads the whole chat again. ${named(c)} averaged ${tok(c.size)} tokens a step over ${plural(c.calls, 'step')}. The saving is what a ${tok(CAP)} limit would have made of the same chats, after the cost of summarizing.`,
      tip:'Finish one feature or fix per chat.', auto:`Or have Hermes summarize sooner, at ${tok(CAP)} tokens. It can lose small details from early in the chat.`,
      cmd:need(L.map(x => x.c.who), s => s.cap > 0 && s.cap <= CAP, n => `hermes -p ${n} config set compression.threshold_tokens ${CAP}`)}); }
  { const L = R.filter(r => r.kind === 'suggest' && r.cost > 0), W = by(L, r => r.who).filter(x => x.cost >= .5).map(x => x.k);
    if(L.length) add({id:'suggest', save:sum(L, 'cost'), ...split(L, 'cost', r => r.at), title:'Turn off the suggested next message',
      why:`After each answer, Hermes guesses what you’ll type next. It did that ${plural(sum(L, 'calls'), 'time')}, reading the whole chat each time.`,
      tip:'', auto:'If you don’t use those gray suggestions, switch them off.', cmd:need(W, s => !s.suggest, n => `hermes -p ${n} config set display.prompt_suggestions false`)}); }
  { const L = R.filter(r => r.kind === 'job' && r.cost > 0), c = sum(L, 'cost'), s = split(L, 'cost', r => r.at);
    if(c >= 1) out.push({id:'jobs', save:null, cost:c, title:'Try a lighter model for scheduled jobs', why:`Scheduled jobs used ${[s.plan > 0 ? pct(s.plan, planned) + ' of your ' + plan + ' use' : '', s.paid >= .01 ? usd(s.paid) : ''].filter(Boolean).join(' and ')}, on ${[...new Set(L.map(r => r.model))].join(' and ')}. Simple lookups and reminders often do fine on a smaller model.`,
      tip:'Ask Hermes to list your scheduled jobs with their models, then switch one and compare the answers.', auto:'', cmd:[]}); }
  out.sort((a, b) => (b.save || 0) - (a.save || 0));
  const S = out.filter(x => x.save), all = k => sum(S, k);
  return {L:out, total, planned, plan, savePlan:Math.min(planned, all('plan')), savePaid:Math.min(total - planned, all('paid'))};
}

/* is the plan on course to last until it resets? */
const LEN = w => /week/i.test(w.label) ? 7 * 86400 : 5 * 3600;
function pace(w, now){
  const len = LEN(w), gone = Math.min(1, Math.max(0, 1 - (w.resets - now) / len)), end = gone > 0 ? w.used / gone : 0;
  return {gone:gone * 100, end, sure:gone >= .15, out:end > 100 ? w.resets - len + len * gone * 100 / w.used : 0};
}
const at = t => new Date(t * 1000).toLocaleString(undefined, {weekday:'long', hour:'numeric', minute:'2-digit', hour12:o.hour12()});
const svc = (u, p) => p === 'local' ? 'Your own computer' : p === 'unknown' ? 'Unknown service' : u.names[p] || p;
/* one card for each service with a plan that starts over, like a weekly limit. None yet: say so once */
function plans(u){
  const now = Date.now() / 1000, L = Object.entries(u.accounts).filter(([, a]) => a.windows.some(w => w.resets)), many = L.length > 1;
  return L.map(([p, a]) => plan(u, p, a, now, many)).join('');
}
function plan(u, id, a, now, many){
  const W = a.windows.filter(w => w.resets > now), main = W.find(w => /week/i.test(w.label)) || W[0], nm = svc(u, id);
  if(!main) return `<section class="pnl"><h2>${esc(nm)} plan</h2><p class="soft">Your plan has reset since the last reading. A new one comes within the hour or so.</p></section>`;
  const p = pace(main, now), left = Math.max(0, 100 - main.used), say = main.used >= 100 ? 'You’ve reached the limit.' : !p.sure ? 'It’s too early to tell how long it will last.' : p.out ? `At this pace it runs out ${esc(at(p.out))}.` : p.end < 60 ? `At this pace you’ll use about ${Math.round(p.end)}%, so there’s room for bigger work.` : `At this pace you’ll use about ${Math.round(p.end)}%, so it should last.`;
  const past = u.weeks.filter(w => w[3] === id && w[0] < now && w[1] === main.label).slice(-4);
  return `<section class="pnl uplan"><div class="top"><h2>${/week/i.test(main.label) ? 'This week’s ' + esc(nm) + ' plan' : esc(nm) + ', ' + esc(main.label.toLowerCase())}</h2><span class="small ${now - a.at > 4 * 3600 ? 'late' : 'soft'}">Checked ${esc(when(a.at))}</span></div>
    <p class="uleft"><b>${Math.round(left)}% left</b> <span class="soft">until ${esc(at(main.resets))}</span></p>
    <div class="ubar" role="img" aria-label="${Math.round(main.used)}% used, with ${Math.round(p.gone)}% of the time gone"><i class="${p.sure && p.out ? 'hot' : ''}" style="width:${Math.min(100, main.used)}%"></i><u style="left:${p.gone}%"></u></div>
    <p class="small soft ukey"><span>${Math.round(main.used)}% used</span><span>The line is today: ${Math.round(p.gone)}% of the time has passed</span></p>
    <p class="${p.sure && p.out || main.used >= 100 ? 'late' : ''}">${say}</p>
    ${W.filter(w => w !== main).map(w => `<div class="nrow"><div><span>${esc(w.label)}</span><span class="soft small">Resets ${esc(at(w.resets))}</span></div><b>${Math.round(Math.max(0, 100 - w.used))}% left</b></div>`).join('')}
    ${past.length ? `<div class="nrow"><div><span>Used in past weeks</span></div><span class="soft">${past.map(w => Math.round(w[2]) + '%').join(', ')}</span></div>` : ''}</section>`;
}
/* ---------- services with a monthly budget. day 31 means the last day of a shorter month ---------- */
const on = (y, m, n) => { const x = new Date(Date.UTC(y, m + 1, 0, 12)); if(n < x.getUTCDate()) x.setUTCDate(n); return x.toISOString().slice(0, 10); };
function month(today, n){ const y = +today.slice(0, 4), m = +today.slice(5, 7) - 1, a = on(y, m, n); return a <= today ? [a, on(y, m + 1, n)] : [on(y, m - 1, n), a]; }
const gap = (a, b) => Math.round((Date.parse(b + 'T12:00:00Z') - Date.parse(a + 'T12:00:00Z')) / 864e5);
/* real charges when the service reports them, else costs worked out from tokens */
function spent(u, p, from){
  const b = u.billed[p], real = !!(b && b.at), L = real ? b.days : u.days.filter(r => r[4] === p).map(r => [r[0], r[10]]);
  return {real, sum:L.reduce((a, x) => x[0] >= from ? a + x[1] : a, 0), first:real ? from : u.days.reduce((a, r) => r[0] < a ? r[0] : a, u.today)};
}
function budget(u, p, b){
  const [from, next] = month(u.today, b.day), s = spent(u, p, from), since = s.first > from ? s.first : from, days = gap(since, u.today) + 1, rate = s.sum / days, left = b.amt - s.sum, last = rate > 0 ? Math.floor(left / rate) : 999;
  return {from, next, ...s, since, days, left, part:since > from, sure:days >= 3 && s.sum > 0, out:left > 0 && last < gap(u.today, next) - 1 ? plus(u.today, last) : ''};
}
const price2 = n => '$' + (n > 0 && n < .01 ? '0.01' : n.toFixed(2));
function money(u){
  const B = o.prefs().budgets || {}, R = by(rows(u, 30), r => r.at), ids = [...new Set([...R.map(x => x.k), ...Object.keys(B)])];
  const row = p => { const b = B[p], x = R.find(r => r.k === p) || {tokens:0, cost:0}, a = u.accounts[p], bl = u.billed[p], v = b && budget(u, p, b), free = p === 'local', inc = !b && inPlan(u, p), notes = a ? [...a.windows.filter(w => !w.resets && w.note).map(w => w.label + ': ' + w.note), ...a.notes] : [], real = !!(bl && bl.at), m = real ? spent(u, p, plus(u.today, -29)).sum : x.cost;
    const src = bl && bl.err === 'key' ? '<p class="late small">The billing key stopped working. Save a new one with keep_usage.py.</p>' : bl && bl.err ? `<p class="soft small">Couldn’t check the bill just now.${real ? ' Last checked ' + esc(when(bl.at)) + '.' : ''}</p>` : '';
    return `<li><div class="top"><h3>${esc(svc(u, p))}</h3>${free || inc ? `<span class="soft">${free ? 'Free' : 'Included in plan'}</span>` : `<b>${b ? price2(Math.max(0, v.left)) + ' left' : m > 0 ? price2(m) : '<span class="soft small">No price</span>'}</b>`}</div>
      ${b ? `<div class="ubar thin" role="img" aria-label="${price2(v.sum)} of ${price2(b.amt)} used"><i class="${v.left <= 0 || v.sure && v.out ? 'hot' : ''}" style="width:${Math.min(100, v.sum / b.amt * 100)}%"></i><u style="left:${Math.min(100, gap(v.from, u.today) / gap(v.from, v.next) * 100)}%"></u></div>
        <p>${price2(v.sum)} of ${price2(b.amt)} used. ${v.left <= 0 ? `<span class="late">That’s the whole budget. It starts over ${esc(dayName(v.next))}.</span>` : !v.sure ? 'It’s too early to tell if it will last.' : v.out ? `<span class="late">At this pace it runs out around ${esc(dayName(v.out))}, before it starts over ${esc(dayName(v.next))}.</span>` : `At this pace it lasts until it starts over ${esc(dayName(v.next))}.`}</p>
        ${v.part ? `<p class="soft small">Counted from ${esc(dayName(v.since))}, when these records start.</p>` : ''}` : `<p class="soft">${tok(x.tokens)} tokens in the last 30 days.</p>`}
      ${notes.map(n => `<p class="soft small">${esc(n.replace(/\s*[•·]\s*/g, ', '))}</p>`).join('')}${inc ? `<details><summary>What it would cost per token</summary><p>${m > 0 ? `<b>${price2(m)}</b> in the last 30 days at pay-as-you-go prices. Your plan covers this, so it isn’t a charge.` : 'Hermes’ catalog has no price for what you used here.'}${u.skipped.length ? ' Use by ' + esc(u.skipped.map(who).join(', ')) + ' isn’t included.' : ''}</p></details>` : ''}${free || inc ? '' : `<p class="soft small">${real ? 'From ' + esc(svc(u, p)) + '’s own billing, for all use of the account.' : (m > 0 || b ? 'Worked out from tokens and list prices.' : 'Hermes’ catalog has no price for what you used here.') + (u.skipped.length ? ' Use by ' + esc(u.skipped.map(who).join(', ')) + ' isn’t included.' : '')}</p>`}${src}
      ${free || inc ? '' : edit === p ? `<form data-uform="${esc(p)}" class="ubud"><label>Monthly amount, in dollars<input name="amt" inputmode="decimal" autocomplete="off" value="${b ? b.amt : ''}" required></label><label>Starts over on day<input name="day" type="number" min="1" max="31" value="${b ? b.day : 1}" required></label><div class="row"><button class="btn primary">Save budget</button><button type="button" class="btn" data-uedit="">Cancel</button>${b ? `<button type="button" class="btn danger" data-udrop="${esc(p)}">Remove</button>` : ''}</div><p class="late small" role="alert"></p></form>` : `<button type="button" class="linkish" data-uedit="${esc(p)}">${b ? 'Change budget' : 'Set a monthly budget'}</button>`}</li>`; };
  return ids.length ? `<section class="pnl utips"><h2>Services</h2><p class="soft">Set a budget for the ones you top up. New services show up here once you use them.</p><ul>${ids.map(row).join('')}</ul></section>` : '';
}
function setBudget(p, b){ const P = o.prefs(); P.budgets = {...P.budgets}; if(b) P.budgets[p] = b; else delete P.budgets[p]; o.savePrefs(); edit = ''; draw(); }
function tips(u){
  const A = advice(u);
  const one = x => `<li><div class="top"><h3>${esc(x.title)}</h3><b>${x.save == null ? '' : esc([x.plan > 0 ? 'About ' + pct(x.plan, A.planned) : '', x.paid >= 1 || !(x.plan > 0) ? 'About ' + usd(x.paid) : ''].filter(Boolean).join(', '))}</b></div><p>${esc(x.why)}</p>${x.tip ? `<p>${esc(x.tip)}</p>` : ''}${x.cmd.length ? `<details><summary>Change it in Hermes</summary><p>${esc(x.auto)} Run this in the Hermes shell. It applies to new chats.</p>${x.cmd.map(c => `<div class="keyrow"><code>${esc(c)}</code><button type="button" class="btn small" data-ucopy="${esc(c)}">Copy</button></div>`).join('')}</details>` : x.auto ? '<p class="good small">The Hermes setting for this is on. These numbers drop as older chats leave the list.</p>' : ''}</li>`;
  return `<section class="pnl utips"><h2>What to change</h2>${A.L.length ? `<p class="soft">${A.savePlan > 0 ? `Roughly ${pct(A.savePlan, A.planned)} of your ${esc(A.plan)} use in the last 30 days looks avoidable.` : ''}${A.savePaid >= 1 ? ` Roughly ${usd(A.savePaid)} of the ${usd(A.total - A.planned)} you pay for by token looks avoidable.` : ''}${A.savePlan > 0 || A.savePaid >= 1 ? '' : 'From the last 30 days.'}</p><ul>${A.L.map(one).join('')}</ul>` : `<p class="soft">${A.total ? 'Nothing stands out in the last 30 days.' : 'Suggestions show up once there’s some use to look at.'}</p>`}</section>`;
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
  return `<section class="pnl"><h2>Biggest chats and jobs</h2><p class="soft">Totals for each one, if used in the last 30 days.</p>${L.map(c => `<div class="nrow"><div><span>${esc(c.title || (c.kind === 'job' ? 'Scheduled job' : 'Untitled chat'))}</span><span class="soft small">${esc(who(c.who))}, ${plural(c.calls, 'step')}, ${tok(c.size)} tokens each${c.back ? `, ${plural(c.back, 'full reload')}` : ''}</span></div><b>${usd(c.cost)}</b></div>`).join('')}</section>`;
}
function draw(){
  if(!d) return void (box.innerHTML = `<p class="soft">${err ? 'Couldn’t load this. Reload the page to try again.' : 'Loading…'}</p>`);
  const u = d.usage, open = new Set([...box.querySelectorAll('.utips details[open]')].map(x => x.closest('li').querySelector('h3').textContent));
  if(!d.connected) return void (box.innerHTML = '<section class="pnl"><h2>Connect Hermes first</h2><p class="soft">This page shows what Hermes uses. <button type="button" class="linkish" data-tabto="account">Open Settings</button></p></section>');
  if(!u) return void (box.innerHTML = '<section class="pnl"><h2>Waiting for the first numbers</h2><p class="soft">Put keep_usage.py next to keep_sync.py in Hermes. The numbers arrive with the next update, usually within 10 minutes.</p></section>');
  const old = Date.now() / 1000 - d.updated > 3600;
  box.innerHTML = `${old ? `<p class="late">Hermes hasn’t sent new numbers since ${esc(when(d.updated))}.</p>` : ''}<div class="ugrid">${plans(u)}${money(u)}${tips(u)}${where(u)}${chats(u)}</div>
    <p class="soft small unote">Dollar amounts are token counts at pay-as-you-go prices, from Hermes or its model catalog. With a subscription, they show what uses it up, not what you’re billed. “No price” means neither lists that model.${u.skipped.length ? ` Not counted: ${esc(u.skipped.map(who).join(', '))}.` : ''}</p>`;
  for(const x of box.querySelectorAll('details')) if(open.has(x.closest('li').querySelector('h3').textContent)) x.open = true;
}
function load(){ if(busy || edit) return; busy = true; if(!d) draw(); api('/api/hermes/usage').then(r => { d = r; err = false; }, e => { err = !d; if(d) fail(e); }).then(() => { busy = false; draw(); }); }
box.addEventListener('click', e => { const b = e.target.closest('button'); if(!b) return;
  if(b.dataset.uspan){ span = +b.dataset.uspan; draw(); box.querySelector(`[data-uspan="${span}"]`).focus({preventScroll:true}); }
  if('uedit' in b.dataset){ const was = edit; edit = b.dataset.uedit; draw(); const f = edit ? box.querySelector('[name=amt]') : box.querySelector(`[data-uedit="${was}"]`); if(f) f.focus({preventScroll:true}); }
  if(b.dataset.udrop) setBudget(b.dataset.udrop, null);
  if(b.dataset.ucopy){ const c = b.previousElementSibling, pick = () => { getSelection().selectAllChildren(c); toast('Selected. Copy it from here.'); }; if(navigator.clipboard) navigator.clipboard.writeText(b.dataset.ucopy).then(() => toast('Copied'), pick); else pick(); } });
box.addEventListener('submit', e => { e.preventDefault(); const f = e.target, amt = Math.round(+f.elements.amt.value.replace(/[$,\s]/g, '') * 100) / 100, n = +f.elements.day.value;
  if(!(amt > 0 && amt <= 100000)) return void (f.querySelector('[role=alert]').textContent = 'Enter an amount above zero, like 10.');
  setBudget(f.dataset.uform, {amt, day:n}); toast('Budget saved'); });
return {load};
};
