/* Ask AI: one page for everything. Each section prepares a short summary from a fixed list of allowed fields; this page puts the
   ones you pick under your question as text to copy into any AI chat. The Keep never sends it anywhere. */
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
let A = null, on = new Set(), q = '', hide = true, round = true, last = null;

/* everything in a summary was written by one of this person's apps: use only the parts we expect */
function tidy(x){
  const a = ctx.app(x.app), d = x.data; if(!a) return null; const out = {};
  for(const k of ['11', '10', '01', '00']){ const o = (d.out || {})[k]; if(!o) continue; out[k] = {key:arr(o.key).filter(p => Array.isArray(p) && S(p[0]) && S(p[1])).map(p => [p[0], p[1]]), lines:Object.fromEntries(Object.entries(o.lines || {}).map(([i, l]) => [i, arr(l).map(String)]))}; }
  return {id:a.id, a, name:ctx.short(a.title), updated:x.updated, rules:arr(d.rules).map(String), codes:S(d.codes), rounds:S(d.rounds), never:S(d.never), out,
    examples:arr(d.examples).filter(e => e && S(e.q)).map(e => ({q:e.q, use:arr(e.use).map(String)})), sections:arr(d.sections).filter(s => s && S(s.id)).map(s => ({id:s.id, label:S(s.label) || s.id, title:S(s.title) || S(s.label) || s.id, hint:S(s.hint), on:!!s.on}))};
}
const pick = a => a.out[(hide ? '1' : '0') + (round && a.rounds ? '1' : '0')] || a.out[(hide ? '1' : '0') + '0'] || {key:[], lines:{}}, used = a => a.sections.filter(s => on.has(a.id + ':' + s.id) && (pick(a).lines[s.id] || []).length);
function build(){
  const key = [], taken = new Map(), body = [], rules = []; let rounded = false; const names = [];
  for(const a of A){ const L = used(a); if(!L.length) continue; const o = pick(a), swap = [];
    names.push(a.name); rules.push(...a.rules.map(r => `- About ${a.name}: ${r}`)); if(round && a.rounds) rounded = true;
    for(const [code, real] of o.key){ let c = code; if(taken.has(code) && taken.get(code) !== real){ c = `${code} (${a.name})`; swap.push([code, c]); } taken.set(c, real); key.push([c, real]); }   // two sections can both have a "Bill A"
    let txt = L.map(s => `\n## ${a.name}: ${s.title}\n` + o.lines[s.id].join('\n')).join('\n');
    if(swap.length){ const m = new Map(swap); txt = txt.replace(new RegExp('(?<![\\p{L}\\p{N}])(' + [...m.keys()].sort((x, y) => y.length - x.length).map(reE).join('|') + ')(?![\\p{L}\\p{N}])', 'gu'), x => m.get(x)); }
    body.push(hideWords(txt)); }
  let ask = q; if(hide) for(const [c, real] of key.slice().sort((x, y) => y[1].length - x[1].length)) if(real.length > 2) ask = ask.replace(wordRe(real), () => c);
  ask = clean(ask); const now = new Date(), shownKey = key.filter(([c]) => body.some(t => t.includes(c)) || ask.includes(c));
  const text = ['MY QUESTION', ask || '(type your question here)', '', 'HOW TO ANSWER', '- Start with a direct answer in one or two sentences, then the reasons, then what to do next.', '- Use the numbers below. Where a figure is already worked out, use it instead of recalculating.',
    '- Say which assumptions you make. If something you need is missing, tell me what it is instead of guessing.', ...(names.length > 1 ? ['- The data covers several parts of my life. Point out where they affect each other.'] : []), ...rules,
    ...(hide && shownKey.length ? [`- Names are replaced with codes, like "${shownKey[0][0]}". Use the codes exactly as written, and don't ask for the real names.`] : []), ...(rounded ? ['- Amounts are rounded for privacy, so totals may be slightly off.'] : []),
    '', 'MY DATA', 'Now: ' + now.toLocaleDateString('en-US', {weekday:'long', month:'long', day:'numeric', year:'numeric'}), ...body].join('\n');
  return {text, key:shownKey, names, changed:!!q.trim() && ask !== q.replace(/\s+/g, ' ').trim()};
}
function decode(text, key){ const m = new Map(key); if(!m.size) return text; return text.replace(new RegExp('(?<![\\p{L}\\p{N}])(' + [...m.keys()].sort((a, b) => b.length - a.length).map(reE).join('|') + ')(?![\\p{L}\\p{N}])', 'gu'), x => m.get(x) || x); }
async function copy(txt){ try { if(navigator.clipboard && isSecureContext){ await navigator.clipboard.writeText(txt); return true; } } catch(e) {} const o = $('#aOut'); try { o.focus(); o.select(); return document.execCommand('copy'); } catch(e) { return false; } }
function say(t, bad){ const e = $('#aSay'); e.textContent = t; e.className = 'small ' + (bad ? 'late' : 'good'); }
async function doCopy(){ if(!q.trim()){ say('Pick an example or type a question first.', true); $('#aQ').focus(); return; } if(last.key.length){ store.key = last.key; keep(); } const ok = await copy(last.text); say(ok ? 'Copied. Paste it into your AI chat.' : 'This browser blocked copying. Select the text and copy it.', !ok); }

function update(){
  last = build(); $('#aOut').value = last.text; $('#aLen').textContent = last.text.length.toLocaleString('en-US') + ' characters'; $('#aSwap').hidden = !last.changed;
  $('#aNone').hidden = last.names.length > 0; $('#aBack').hidden = !(last.key.length || store.key.length);
  for(const b of ctx.box.querySelectorAll('[data-topic]')){ const a = A.find(x => x.id === +b.dataset.topic); b.setAttribute('aria-pressed', String(a.sections.some(s => on.has(a.id + ':' + s.id)))); }
  const picked = A.filter(a => a.sections.some(s => on.has(a.id + ':' + s.id))), P = picked.length ? picked : A, n = picked.length === 1 ? 6 : picked.length ? 3 : 1;
  $('#aEx').innerHTML = P.flatMap(a => a.examples.slice(0, n).map((e, i) => `<button type="button" class="chip" data-ex="${a.id}:${i}">${E(e.q)}</button>`)).join('');
  $('#aFine').innerHTML = picked.map(a => `<h3>${E(a.name)}</h3>` + a.sections.map(s => { const none = !(pick(a).lines[s.id] || []).length; return `<div class="opt"><label><input type="checkbox" data-part="${E(a.id + ':' + s.id)}"${on.has(a.id + ':' + s.id) ? ' checked' : ''}><span>${E(s.label)}${s.hint || none ? `<span class="soft small block">${E(none ? 'Nothing there yet' : s.hint)}</span>` : ''}</span></label></div>`; }).join('') + (a.never ? `<p class="soft small"><b>Never included:</b> ${E(a.never)}</p>` : '')).join('') || '<p class="soft">Pick a topic first.</p>';
}
function draw(){
  if(!A.length){ ctx.box.innerHTML = '<div class="pnl"><p class="soft">Nothing to ask about yet. Open a section you’ve added something to, then come back.</p></div>'; return; }
  ctx.box.innerHTML = `<div class="ask"><div class="pnl"><h2>What’s it about?</h2><div class="chips2" role="group" aria-label="Topics">${A.map(a => `<button type="button" class="chip" data-topic="${a.id}" aria-pressed="false">${E(a.name)}</button>`).join('')}</div>
    <label class="alab" for="aQ">Your question</label><textarea id="aQ" rows="3" placeholder="Can I afford a week off in June?"></textarea><p class="soft small" id="aSwap" hidden>The copied text leaves out some details from your question, such as names or phone numbers.</p>
    <p class="soft small">Or start with one of these</p><div class="chips2" id="aEx"></div>
    <details><summary>Choose exactly what’s shared</summary><div id="aFine"></div></details>
    <details><summary>Privacy</summary><div class="opt"><label><input type="checkbox" id="aHide"${hide ? ' checked' : ''}><span>Swap names for codes<span class="soft small block">A bill or person becomes “Bill A” or “Person A”.</span></span></label></div><div class="opt"><label><input type="checkbox" id="aRound"${round ? ' checked' : ''}><span>Round amounts</span></label></div>
      <label class="alab" for="aW">Always hide these words</label><input id="aW" autocomplete="off" placeholder="Names, employer, town, separated by commas"></details></div>
  <div class="pnl"><div class="top"><h2>What gets copied</h2><span class="soft small" id="aLen"></span></div><textarea id="aOut" rows="16" readonly aria-label="What gets copied"></textarea><p class="soft small" id="aNone">No topic is picked, so the AI would only see your question.</p>
    <p class="soft small">Read it before you paste it. The Keep can’t spot every personal detail, and the AI company sees what you paste.</p>
    <div class="row"><button type="button" class="btn primary" id="aCopy">Copy</button>${CHATS.map(([n, u]) => `<a class="btn" href="${u}" target="_blank" rel="noopener noreferrer" data-go>Copy, open ${n}</a>`).join('')}</div><p id="aSay" role="status" class="small"></p>
    <details id="aBack" hidden><summary>Put the real names back in an answer</summary><textarea id="aIn" rows="4" aria-label="The AI’s answer" placeholder="Paste the answer here. It stays in this browser."></textarea><div id="aDec"></div></details></div></div>`;
  $('#aQ').value = q; $('#aW').value = store.words;
  $('#aQ').oninput = e => { q = e.target.value; say(''); update(); }; $('#aW').oninput = e => { store.words = e.target.value; keep(); update(); };
  $('#aHide').onchange = e => { hide = e.target.checked; update(); }; $('#aRound').onchange = e => { round = e.target.checked; update(); };
  $('#aIn').oninput = e => { $('#aDec').textContent = decode(e.target.value, [...last.key, ...store.key.filter(k => !last.key.some(x => x[0] === k[0]))]); }; $('#aCopy').onclick = doCopy;
  for(const a of ctx.box.querySelectorAll('[data-go]')) a.onclick = e => { if(!q.trim()) e.preventDefault(); doCopy(); };
  update();
}
ctx.box.addEventListener('click', e => { const b = e.target.closest('[data-topic],[data-ex]'); if(!b) return;
  if(b.dataset.topic){ const a = A.find(x => x.id === +b.dataset.topic), ids = a.sections.map(s => a.id + ':' + s.id); if(ids.some(i => on.has(i))) ids.forEach(i => on.delete(i)); else a.sections.filter(s => s.on).forEach(s => on.add(a.id + ':' + s.id)); }
  else { const [id, i] = b.dataset.ex.split(':').map(Number), a = A.find(x => x.id === id), x = a.examples[i]; q = x.q; $('#aQ').value = q; a.sections.forEach(s => on.delete(id + ':' + s.id)); x.use.forEach(u => on.add(id + ':' + u)); }
  say(''); update(); });
ctx.box.addEventListener('change', e => { const p = e.target.dataset.part; if(p){ if(e.target.checked) on.add(p); else on.delete(p); update(); } });
return {open(){ ctx.api('/api/ask').then(r => { const L = r.apps.map(tidy).filter(Boolean), o = ctx.order(L.map(x => x.a)); A = L.sort((x, y) => o.indexOf(x.a) - o.indexOf(y.a)); draw(); }).catch(ctx.fail); }};
};
