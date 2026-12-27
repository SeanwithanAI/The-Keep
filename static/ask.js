/* Ask AI: one page for everything. Each section prepares a short summary from a fixed list of allowed fields; this page puts the
   ones you pick under your question. With Hermes connected in Settings, Ask sends it there and shows the answer here.
   Otherwise it's text to copy into any AI chat. Nothing is sent until you press the button. */
window.PVAsk = function (ctx) {
'use strict';
const E = ctx.esc, LS = 'pv-ask', CHATS = [['Claude', 'https://claude.ai/new'], ['ChatGPT', 'https://chatgpt.com/'], ['Gemini', 'https://gemini.google.com/app']];
const reE = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), wordRe = w => new RegExp('(?<![\\p{L}\\p{N}])' + reE(w) + '(?![\\p{L}\\p{N}])', 'giu');
const store = (() => { try { return Object.assign({words:'', key:[]}, JSON.parse(localStorage.getItem(LS) || '{}')); } catch(e) { return {words:'', key:[]}; } })();
const keep = () => { try { localStorage.setItem(LS, JSON.stringify(store)); } catch(e) {} };
const PATTERNS = [[/[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/gi, '[email]'], [/\b(?:https?:\/\/|www\.)\S+/gi, '[link]'], [/\b\d{3}-\d{2}-\d{4}\b/g, '[ID number]'], [/(?:\+?1[-. ]?)?(?:\(\d{3}\) ?|\b\d{3}[-. ])\d{3}[-. ]\d{4}\b/g, '[phone]'],
  [/\b(?=[A-HJ-NPR-Z0-9]*\d)(?=[A-HJ-NPR-Z0-9]*[A-HJ-NPR-Z])[A-HJ-NPR-Z0-9]{17}\b/g, '[ID number]'], [/\b\d(?:[ -]?\d){8,18}\b/g, m => /^(19|20)\d\d-\d\d-\d\d/.test(m) ? m : '[number]']];
const words = () => store.words.split(/[,\n]/).map(w => w.trim()).filter(w => w.length > 1).sort((a, b) => b.length - a.length);
const hideWords = t => { for(const w of words()) t = t.replace(wordRe(w), '[hidden]'); return t; };
const clean = t => { t = hideWords(t.replace(/\s+/g, ' ').trim()); for(const [re, to] of PATTERNS) t = t.replace(re, to); return t; };
const $ = s => ctx.box.querySelector(s), S = v => typeof v === 'string' ? v : '', arr = v => Array.isArray(v) ? v : [];
let agent = false, conv = null, A = null, on = new Set(), q = '', hide = true, round = true, last = null;
/* floor plans are read from the section when picked, so they're never out of date and never stored here: "section:house" → what came back */
const PL = new Map(), pk = (a, p) => a.id + ':plan:' + p.id, planOf = (a, p) => { const x = on.has(pk(a, p)) && PL.get(pk(a, p)); return x && x.got ? x.got : null; }, plansIn = a => a.plans.map(p => planOf(a, p)).filter(Boolean);
async function readPlan(a, p, quiet){ const k = pk(a, p); if(!quiet || !PL.has(k)) PL.set(k, {busy:true}); try { const o = await ctx.change(a.id, {mode:'read', plan:p.id}), v = o.plan || {}, side = s => ({key:arr((s || {}).key).filter(x => Array.isArray(x) && S(x[0]) && S(x[1])), text:S((s || {}).text)}); PL.set(k, {got:{on:side(v.on), off:side(v.off), rules:arr(o.rules).map(String), guide:arr(o.guide).map(String)}}); } catch(e) { PL.set(k, {err:e.message || 'That plan couldn’t be read.'}); } if($('#aOut')) update(); }

/* everything in a summary was written by one of this person's apps: use only the parts we expect */
function tidy(x){
  const a = ctx.app(x.app), d = x.data; if(!a) return null; const out = {};
  for(const k of ['11', '10', '01', '00']){ const o = (d.out || {})[k]; if(!o) continue; out[k] = {key:arr(o.key).filter(p => Array.isArray(p) && S(p[0]) && S(p[1])).map(p => [p[0], p[1]]), lines:Object.fromEntries(Object.entries(o.lines || {}).map(([i, l]) => [i, arr(l).map(String)]))}; }
  return {id:a.id, a, name:ctx.short(a.title), updated:x.updated, rules:arr(d.rules).map(String), codes:S(d.codes), rounds:S(d.rounds), never:S(d.never), can:arr(d.can).filter(x => S(x)).slice(0, 40), plans:arr(d.plans).filter(p => p && S(p.id) && S(p.name)).slice(0, 12).map(p => ({id:p.id, name:p.name})), out,
    examples:arr(d.examples).filter(e => e && S(e.q)).map(e => ({q:e.q, use:arr(e.use).map(String)})), sections:arr(d.sections).filter(s => s && S(s.id)).map(s => ({id:s.id, label:S(s.label) || s.id, title:S(s.title) || S(s.label) || s.id, hint:S(s.hint), on:!!s.on}))};
}
const pick = a => a.out[(hide ? '1' : '0') + (round && a.rounds ? '1' : '0')] || a.out[(hide ? '1' : '0') + '0'] || {key:[], lines:{}}, used = a => a.sections.filter(s => on.has(a.id + ':' + s.id) && (pick(a).lines[s.id] || []).length);
function build(){
  const key = [], taken = new Map(), body = [], rules = []; let rounded = false; const names = [];
  for(const [a, L, o] of A.flatMap(a => { const pl = plansIn(a); return [[a, used(a), pick(a)], ...pl.map(g => [a, g.rules, hide ? g.on : g.off])]; })){ const plan = o.text !== undefined, swap = []; if(!plan && !L.length) continue;
    if(!names.includes(a.name)) names.push(a.name); for(const r of plan ? L : a.rules){ const s = `- About ${a.name}: ${r}`; if(!rules.includes(s)) rules.push(s); } if(!plan && round && a.rounds) rounded = true;
    for(const [code, real] of o.key){ let c = code; if(taken.has(code) && taken.get(code) !== real){ c = `${code} (${a.name})`; swap.push([code, c]); } taken.set(c, real); key.push([c, real]); }   // two sections can both have a "Bill A"
    let txt = plan ? `\n## ${a.name}: floor plan\n` + o.text : L.map(s => `\n## ${a.name}: ${s.title}\n` + o.lines[s.id].join('\n')).join('\n');
    if(swap.length){ const m = new Map(swap); txt = txt.replace(new RegExp('(?<![\\p{L}\\p{N}])(' + [...m.keys()].sort((x, y) => y.length - x.length).map(reE).join('|') + ')(?![\\p{L}\\p{N}])', 'gu'), x => m.get(x)); }
    body.push(hideWords(txt)); }
  let ask = q; if(hide) for(const [c, real] of key.slice().sort((x, y) => y[1].length - x[1].length)) if(real.length > 2) ask = ask.replace(wordRe(real), () => c);
  ask = clean(ask); const now = new Date(), shownKey = key.filter(([c]) => body.some(t => t.includes(c)) || ask.includes(c));
  const can = agent ? A.filter(a => a.can.length) : [], how = can.length ? ['', 'CHANGING THINGS', '- Only if I ask you to add, log or change something: say in a sentence what you suggest, then end with one block in exactly this form:', '```keep-changes', '[{"section": "...", "do": "...", ...}]', '```',
    '- Use only the section names and changes listed here, at most 40. If I ask for something not listed, or something needed is missing, say so and leave the block out.', '- Nothing is saved until I look at it and approve it, so never say it is done.', ...can.flatMap(a => (plansIn(a)[0] || {guide:a.can}).guide.map(x => !/^\w+: /.test(x) ? `- section "${a.name}": ${x}` : `- section "${a.name}", do ${x.replace(/^(\w+): /, '"$1": ')}`))] : [];
  const text = ['MY QUESTION', ask || '(type your question here)', '', 'HOW TO ANSWER', '- Start with a direct answer in one or two sentences, then the reasons, then what to do next.', '- Use the numbers below. Where a figure is already worked out, use it instead of recalculating.',
    '- Say which assumptions you make. If something you need is missing, tell me what it is instead of guessing.', ...(names.length > 1 ? ['- The data covers several parts of my life. Point out where they affect each other.'] : []), ...rules,
    ...(hide && shownKey.length ? [`- Names are replaced with codes, like "${shownKey[0][0]}". Use the codes exactly as written, and don't ask for the real names.`] : []), ...(rounded ? ['- Amounts are rounded for privacy, so totals may be slightly off.'] : []),
    ...how, '', 'MY DATA', 'Now: ' + now.toLocaleDateString('en-US', {weekday:'long', month:'long', day:'numeric', year:'numeric'}) + (how.length ? ` (${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, '0')}-${String(now.getDate()).padStart(2, '0')})` : ''), ...body].join('\n');
  return {text, key:shownKey, names, changed:!!q.trim() && ask !== q.replace(/\s+/g, ' ').trim()};
}
function decode(text, key){ const m = new Map(key); if(!m.size) return text; return text.replace(new RegExp('(?<![\\p{L}\\p{N}])(' + [...m.keys()].sort((a, b) => b.length - a.length).map(reE).join('|') + ')(?![\\p{L}\\p{N}])', 'gu'), x => m.get(x) || x); }
async function copy(txt){ try { if(navigator.clipboard && isSecureContext){ await navigator.clipboard.writeText(txt); return true; } } catch(e) {} const o = $('#aOut'); try { o.focus(); o.select(); return document.execCommand('copy'); } catch(e) { return false; } }
function say(t, bad){ const e = $('#aSay'); e.textContent = t; e.className = 'small ' + (bad ? 'late' : 'good'); }
async function doCopy(){ if(!q.trim()){ say('Pick an example or type a question first.', true); $('#aQ').focus(); return; } if(last.key.length){ store.key = last.key; keep(); } const ok = await copy(last.text); say(ok ? 'Copied. Paste it into your AI chat.' : 'This browser blocked copying. Select the text and copy it.', !ok); }

const md = t => { const e = String(t).replace(/[&<>"]/g, c => ({'&':'&amp;', '<':'&lt;', '>':'&gt;', '"':'&quot;'}[c])); return e.replace(/^#{1,6} +(.+)$/gm, '<b>$1</b>').replace(/\*\*([^*\n]+)\*\*/g, '<b>$1</b>').replace(/^[*-] +/gm, '• '); }
/* names in a question become the same codes the summary uses */
function coded(t, key){ if(hide) for(const [c, real] of key.slice().sort((x, y) => y[1].length - x[1].length)) if(real.length > 2) t = t.replace(wordRe(real), () => c); return clean(t); }
/* Changes Hermes suggests. It can only suggest: the section checks each one against its own short list and says what would change, and nothing is saved until you press Apply */
const BLOCK = /```keep-changes\s*([\s\S]*?)(?:```|$)/g, bare = t => t.replace(BLOCK, '').trim();
async function check(P, a, R){ if(!R.length) return; try { const o = await ctx.change(a.id, {mode:'check', items:R.map(r => r.x)}); if(o.chain) (P.chain = P.chain || new Set()).add(a); R.forEach((r, i) => { const w = arr(o.rows)[i] || {error:'That couldn’t be checked.'}; if(w.error){ r.err = String(w.error); r.need = !!r.row || !!r.need; r.row = null; r.on = false; } else { if(r.need) r.on = true; r.need = false; r.err = ''; r.row = {title:String(w.title), from:String(w.from), to:String(w.to)}; } }); } catch(e) { R.forEach(r => { r.err = e.message; r.on = false; }); } }
/* some changes build on earlier ones in the same list, so unticking one means looking at the rest again */
async function recheck(C, P, a){ const n = P.turn = (P.turn || 0) + 1; P.wait = true; drawAns(); await check(P, a, P.rows.filter(r => r.a === a && (r.on || r.need))); if(P.turn !== n) return; P.wait = false; if(conv === C) drawAns(); }
async function propose(C, text){
  const L = [...text.matchAll(BLOCK)]; if(!L.length) return; const P = {rows:[], state:'checking', note:''}; C.P = C.P || {}; C.P[C.L.length - 1] = P; let X = [];
  try { X = L.flatMap(m => { const j = JSON.parse(m[1]); return Array.isArray(j) ? j : [j]; }); } catch(e) { P.state = 'done'; P.note = 'Hermes suggested a change, but it couldn’t be read. Ask again.'; return drawAns(); }
  const real = v => typeof v === 'string' ? decode(v, C.key) : v;
  for(const x of X.slice(0, 40)){ if(!x || typeof x !== 'object') continue; const a = A.find(a => a.can.length && a.name.toLowerCase() === String(x.section || '').toLowerCase().trim()), y = Object.fromEntries(Object.entries(x).filter(([k]) => k !== 'section').map(([k, v]) => [k, k === 'do' ? v : real(v)])); P.rows.push({a, x:y, on:!!a, err:a ? '' : 'The Keep can’t make changes there.'}); }
  if(X.length > 40) P.note = 'Only the first 40 changes are shown.'; drawAns();
  for(const a of new Set(P.rows.map(r => r.a).filter(Boolean))) await check(P, a, P.rows.filter(r => r.a === a));
  P.state = P.rows.some(r => r.row) ? 'ask' : 'done'; if(conv !== C) return; drawAns(); const el = [...ctx.box.querySelectorAll('.chg')].pop(); if(el && el.offsetParent) el.scrollIntoView({block:'nearest'});
}
async function decide(C, P, what){
  if(what === 'no'){ C.note = 'I did not apply the changes you suggested.'; P.state = 'done'; P.note = 'Nothing was changed.'; return drawAns(); }
  const undo = what === 'undo', R = P.rows.filter(r => r.row && (undo ? r.saved : r.on)), apps = [...new Set(R.map(r => r.a))]; if(!R.length) return; P.state = 'busy'; P.note = undo ? 'Undoing…' : 'Saving…'; drawAns(); const bad = [], ids = [];
  for(const a of apps){ const Q = R.filter(r => r.a === a); try { const o = await ctx.change(a.id, undo ? {mode:'undo'} : {mode:'apply', items:Q.map(r => r.x), seen:Q.map(r => r.row)}); Q.forEach(r => { r.saved = !undo; }); arr(o.made).forEach(m => { if(m && /^\w{1,20}$/.test(m.id)) ids.push(`${coded(S(m.name), C.key)} = ${m.id}`); }); } catch(e) { bad.push(`${a.name}: ${e.message}`); if(!undo) Q.forEach(r => { r.err = 'Not saved'; }); } }
  const left = P.rows.some(r => r.saved); P.state = left && !undo ? 'saved' : 'done'; P.note = bad.length ? bad.join(' ') : undo ? 'Undone. Everything is back the way it was.' : 'Saved.'; P.bad = bad.length > 0; C.note = undo ? 'I undid the changes you suggested.' : bad.length ? 'Some of the changes you suggested could not be saved.' : `I applied ${R.length === P.rows.length ? 'the' : 'only some of the'} changes you suggested${ids.length ? '. New ids: ' + ids.join(', ') : ''}.`; if(conv === C) drawAns(); setTimeout(refresh, 1800); for(const a of apps) for(const p of a.plans) if(on.has(pk(a, p))) readPlan(a, p, true);
}
/* later questions should see the new numbers */
function refresh(){ ctx.api('/api/ask').then(r => { const L = r.apps.map(tidy).filter(Boolean); A = A.map(a => L.find(x => x.id === a.id) || a); if($('#aOut')) update(); }, () => {}); }
function card(P, i){ const live = P.state === 'ask', n = P.rows.filter(r => r.row && r.on).length;
  return `<div class="chg" role="group" aria-label="Suggested changes"><h3>${P.state === 'saved' ? 'Changed' : live || P.state === 'busy' ? 'Change this?' : 'Suggested changes'}</h3>` + P.rows.map((r, k) => { const t = r.row ? `<span><b>${E(r.a.name)}: ${E(r.row.title)}</b><span class="was">${E(r.row.from)}</span><span class="new"><span class="sr">changes to </span>${E(r.row.to)}</span>${r.err ? `<span class="late small">${E(r.err)}</span>` : ''}</span>` : `<span><b>${E(r.a ? r.a.name : 'Can’t do this one')}</b><span class="${r.err ? 'late' : 'soft'} small">${E(r.err || 'Checking…')}</span></span>`; return live && r.row ? `<label class="cr"><input type="checkbox" data-chg="${i}:${k}"${r.on ? ' checked' : ''}>${t}</label>` : `<div class="cr">${t}</div>`; }).join('')
    + (P.note ? `<p role="status" class="small ${P.bad ? 'late' : 'soft'}">${E(P.note)}</p>` : '') + (live ? `<p class="soft small">Nothing has been changed yet.</p><div class="row"><button type="button" class="btn primary" data-dec="${i}:yes"${n && !P.wait ? '' : ' disabled'}>${n > 1 ? `Apply ${n} changes` : 'Apply'}</button><button type="button" class="btn" data-dec="${i}:no">Don’t change</button></div>` : P.state === 'saved' ? `<div class="row"><button type="button" class="btn" data-dec="${i}:undo">Undo</button></div>` : '') + '</div>'; }
function drawAns(){ const b = $('#aAns'); if(!b) return; b.hidden = !conv; if(!conv) return; const C = conv, w = C.L[C.L.length - 1].role === 'user', dt = t => decode(t, C.key), f = $('#aMore'), had = f && document.activeElement === f, typed = f ? f.value : '';
  b.innerHTML = `<h2>Hermes</h2>` + C.L.map((m, i) => i === 0 ? `<p class="soft">${E(C.q)}</p>` : m.role === 'user' ? `<p class="soft">${E(dt(m.content.replace(/\n\n\(I (?:did not apply|undid|applied)[\s\S]*\)$|\n\n\(Some of the changes[\s\S]*\)$/, '')))}</p>` : `<div class="ans">${md(dt(bare(m.content)))}</div>${C.P && C.P[i] ? card(C.P[i], i) : ''}`).join('') + `<p role="status" class="small ${C.err ? 'late' : 'soft'}">${C.busy ? 'Hermes is answering. This can take a minute or two.' : E(C.err || '')}</p>`
    + (C.busy ? '' : w ? '<div class="row"><button type="button" class="btn" data-ag="again">Try again</button></div>' : C.L.length > 19 ? '<p class="soft small">Start a new question to keep going.</p>' : `<label class="alab" for="aMore">Follow-up</label><textarea id="aMore" rows="2"></textarea><div class="row"><button type="button" class="btn" data-ag="more">Ask</button></div>`);
  if($('#aMore')){ $('#aMore').value = typed; if(had) $('#aMore').focus(); } }
const wait = ms => new Promise(r => setTimeout(r, ms));
async function run(){ const C = conv; C.busy = true; C.err = ''; drawAns(); $('#aAsk').disabled = true;
  try { const j = await ctx.api('/api/agent/ask', {method:'POST', json:{apps:C.apps, messages:C.L}}); let miss = 0;
    for(;;){ await wait(1500); let r; try { r = await ctx.api('/api/agent/job?id=' + encodeURIComponent(j.id)); miss = 0; } catch(e) { if(e.status === 404 || ++miss > 20) throw e; continue; }
      if(r.state === 'done'){ C.L.push({role:'assistant', content:r.text}); propose(C, r.text); break; } if(r.state === 'error') throw new Error(r.error); }
  } catch(e) { C.err = e.message || 'Hermes couldn’t answer.'; }
  C.busy = false; if(conv === C){ drawAns(); if($('#aAsk')) $('#aAsk').disabled = false; } }
function askNow(){ $('#aSay2').textContent = q.trim() ? '' : 'Pick an example or type a question first.'; if(!q.trim()){ $('#aQ').focus(); return; } if(conv && conv.busy) return; if([...PL].some(([k, x]) => on.has(k) && x.busy)){ $('#aSay2').textContent = 'Still reading the plan. Try again in a moment.'; return; }
  conv = {q:q.trim(), key:last.key, apps:A.filter(a => used(a).length || plansIn(a).length).map(a => a.id), L:[{role:'user', content:last.text}]}; run(); $('#aAns').scrollIntoView({block:'nearest'}); }

function update(){
  last = build(); $('#aOut').value = last.text; $('#aLen').textContent = last.text.length.toLocaleString('en-US') + ' characters'; $('#aSwap').hidden = !last.changed;
  $('#aNone').hidden = last.names.length > 0; $('#aBack').hidden = !(last.key.length || store.key.length);
  for(const b of ctx.box.querySelectorAll('[data-topic]')){ const a = A.find(x => x.id === +b.dataset.topic); b.setAttribute('aria-pressed', String(a.sections.some(s => on.has(a.id + ':' + s.id)))); }
  for(const b of ctx.box.querySelectorAll('[data-plan]')){ const [id, p] = b.dataset.plan.split(':'); b.setAttribute('aria-pressed', String(on.has(id + ':plan:' + p))); }
  const ps = [...PL].filter(([k]) => on.has(k)).map(x => x[1]); $('#aPlan').textContent = ps.some(x => x.busy) ? 'Reading the plan…' : (ps.find(x => x.err) || {}).err || (ps.length ? 'The plan’s rooms, sizes and what’s in the walls will be included. You can ask for changes to it.' : ''); $('#aPlan').hidden = !$('#aPlan').textContent;
  const picked = A.filter(a => a.sections.some(s => on.has(a.id + ':' + s.id))), P = picked.length ? picked : A, n = picked.length === 1 ? 6 : picked.length ? 3 : 1;
  $('#aEx').innerHTML = P.flatMap(a => a.examples.slice(0, n).map((e, i) => `<button type="button" class="chip" data-ex="${a.id}:${i}">${E(e.q)}</button>`)).join('');
  $('#aFine').innerHTML = picked.map(a => `<h3>${E(a.name)}</h3>` + a.sections.map(s => { const none = !(pick(a).lines[s.id] || []).length; return `<div class="opt"><label><input type="checkbox" data-part="${E(a.id + ':' + s.id)}"${on.has(a.id + ':' + s.id) ? ' checked' : ''}><span>${E(s.label)}${s.hint || none ? `<span class="soft small block">${E(none ? 'Nothing there yet' : s.hint)}</span>` : ''}</span></label></div>`; }).join('') + (a.never ? `<p class="soft small"><b>Never included:</b> ${E(a.never)}</p>` : '')).join('') || '<p class="soft">Pick a topic first.</p>';
}
function draw(){
  if(!A.length){ ctx.box.innerHTML = '<div class="pnl"><p class="soft">Nothing to ask about yet. Open a section you’ve added something to, then come back.</p></div>'; return; }
  ctx.box.innerHTML = `<div class="ask"><div class="pnl"><h2>What’s it about?</h2><div class="chips2" role="group" aria-label="Topics">${A.map(a => `<button type="button" class="chip" data-topic="${a.id}" aria-pressed="false">${E(a.name)}</button>${a.plans.map(p => `<button type="button" class="chip" data-plan="${a.id}:${E(p.id)}" aria-pressed="false">Plan: ${E(p.name)}</button>`).join('')}`).join('')}</div><p class="soft small" id="aPlan" role="status"></p>
    <label class="alab" for="aQ">Your question</label><textarea id="aQ" rows="3" placeholder="Can I afford a week off in June?"></textarea><p class="soft small" id="aSwap" hidden>What’s shared leaves out some details from your question, such as names or phone numbers.</p>${agent ? '<div class="row"><button type="button" class="btn primary" id="aAsk">Ask Hermes</button></div><p id="aSay2" role="status" class="small late"></p>' : ''}
    <p class="soft small">Or start with one of these</p><div class="chips2" id="aEx"></div>
    <details><summary>Choose exactly what’s shared</summary><div id="aFine"></div></details>
    <details><summary>Privacy</summary><div class="opt"><label><input type="checkbox" id="aHide"${hide ? ' checked' : ''}><span>Swap names for codes<span class="soft small block">A bill or person becomes “Bill A” or “Person A”.</span></span></label></div><div class="opt"><label><input type="checkbox" id="aRound"${round ? ' checked' : ''}><span>Round amounts</span></label></div>
      <label class="alab" for="aW">Always hide these words</label><input id="aW" autocomplete="off" placeholder="Names, employer, town, separated by commas"></details></div>
  <div class="leftcol"><div class="pnl" id="aAns" hidden></div><div class="pnl"><div class="top"><h2>${agent ? 'What gets sent' : 'What gets copied'}</h2><span class="soft small" id="aLen"></span></div><textarea id="aOut" rows="16" readonly aria-label="${agent ? 'What gets sent' : 'What gets copied'}"></textarea><p class="soft small" id="aNone">No topic is picked, so the AI would only see your question.</p>
    <p class="soft small">${agent ? 'The Keep can’t spot every personal detail, so read it first. Hermes passes it to the AI that agent uses.' : 'Read it before you paste it. The Keep can’t spot every personal detail, and the AI company sees what you paste.'}</p>
    ${agent ? '<details><summary>Use another AI instead</summary>' : ''}<div class="row"><button type="button" class="btn${agent ? '' : ' primary'}" id="aCopy">Copy</button>${CHATS.map(([n, u]) => `<a class="btn" href="${u}" target="_blank" rel="noopener noreferrer" data-go>Copy, open ${n}</a>`).join('')}</div>${agent ? '</details>' : ''}<p id="aSay" role="status" class="small"></p>
    <details id="aBack" hidden><summary>Put the real names back in an answer</summary><textarea id="aIn" rows="4" aria-label="The AI’s answer" placeholder="Paste the answer here. It stays in this browser."></textarea><div id="aDec"></div></details></div></div></div>`;
  if(agent) $('#aAsk').onclick = askNow; drawAns();
  $('#aQ').value = q; $('#aW').value = store.words;
  $('#aQ').oninput = e => { q = e.target.value; say(''); update(); }; $('#aW').oninput = e => { store.words = e.target.value; keep(); update(); };
  $('#aHide').onchange = e => { hide = e.target.checked; update(); }; $('#aRound').onchange = e => { round = e.target.checked; update(); };
  $('#aIn').oninput = e => { $('#aDec').textContent = decode(e.target.value, [...last.key, ...store.key.filter(k => !last.key.some(x => x[0] === k[0]))]); }; $('#aCopy').onclick = doCopy;
  for(const a of ctx.box.querySelectorAll('[data-go]')) a.onclick = e => { if(!q.trim()) e.preventDefault(); doCopy(); };
  update();
}
ctx.box.addEventListener('click', e => { const g = e.target.closest('[data-ag]'); if(!g || !conv || conv.busy) return; if(g.dataset.ag === 'more'){ const t = coded($('#aMore').value, conv.key); if(!t) return; conv.L.push({role:'user', content:conv.note ? `${t}\n\n(${conv.note})` : t}); conv.note = ''; $('#aMore').value = ''; } run(); });
ctx.box.addEventListener('click', e => { const b = e.target.closest('[data-plan]'); if(!b) return; const [id, pid] = b.dataset.plan.split(':'), a = A.find(x => x.id === +id), p = a && a.plans.find(x => x.id === pid); if(!p) return; const k = pk(a, p); if(on.has(k)) on.delete(k); else { on.add(k); readPlan(a, p); } say(''); update(); });
ctx.box.addEventListener('click', e => { const b = e.target.closest('[data-topic],[data-ex]'); if(!b) return;
  if(b.dataset.topic){ const a = A.find(x => x.id === +b.dataset.topic), ids = a.sections.map(s => a.id + ':' + s.id); if(ids.some(i => on.has(i))) ids.forEach(i => on.delete(i)); else a.sections.filter(s => s.on).forEach(s => on.add(a.id + ':' + s.id)); }
  else { const [id, i] = b.dataset.ex.split(':').map(Number), a = A.find(x => x.id === id), x = a.examples[i]; q = x.q; $('#aQ').value = q; a.sections.forEach(s => on.delete(id + ':' + s.id)); x.use.forEach(u => on.add(id + ':' + u)); }
  say(''); update(); });
ctx.box.addEventListener('change', e => { const p = e.target.dataset.part; if(p){ if(e.target.checked) on.add(p); else on.delete(p); update(); } });
ctx.box.addEventListener('change', e => { const c = e.target.dataset.chg; if(c && conv && conv.P){ const [i, k] = c.split(':'); const P = conv.P[i], r = P.rows[k]; r.on = e.target.checked; if(P.chain && P.chain.has(r.a)) recheck(conv, P, r.a); else drawAns(); const f = $(`[data-chg="${c}"]`); if(f) f.focus(); } });
ctx.box.addEventListener('click', e => { const b = e.target.closest('[data-dec]'); if(!b || !conv || !conv.P) return; const [i, w] = b.dataset.dec.split(':'), P = conv.P[i]; if(P && !(P.wait && w === 'yes') && P.state === (w === 'undo' ? 'saved' : 'ask')) decide(conv, P, w); });
return {open(){ Promise.all([ctx.api('/api/ask'), ctx.api('/api/agent').catch(() => ({}))]).then(([r, g]) => { agent = !!g.connected; if(!agent) conv = null; const L = r.apps.map(tidy).filter(Boolean), o = ctx.order(L.map(x => x.a)); A = L.sort((x, y) => o.indexOf(x.a) - o.indexOf(y.a)); PL.clear(); draw(); for(const a of A) for(const p of a.plans) if(on.has(pk(a, p))) readPlan(a, p); }).catch(ctx.fail); }};
};
